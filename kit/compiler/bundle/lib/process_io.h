/* Explicit synchronous trusted local child. Linux GNU posix_spawn, no shell. */
#include <spawn.h>
#if !defined(__GLIBC__)
#error "process_run requires glibc 2.34 or newer"
#elif !__GLIBC_PREREQ(2,34)
#error "process_run requires glibc 2.34 or newer"
#endif
#include <poll.h>
#include <sys/syscall.h>
#include <sys/socket.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
#include <time.h>
typedef struct {I m_exit_code,m_signal;bool m_timed_out,m_output_limited;S m_stdout,m_stderr;} LTProcessResult;
static bool lt_proc_error(S *err,const char *message){*err=lt_s(message,strlen(message));return false;}
static void lt_proc_close(int *fd){if(*fd>=0){close(*fd);*fd=-1;}}
static bool lt_proc_high(int fd[2]){
 for(int i=0;i<2;i++)if(fd[i]<3){
  int f=fcntl(fd[i],F_DUPFD_CLOEXEC,3);
  if(f<0){lt_proc_close(&fd[0]);lt_proc_close(&fd[1]);return false;}
  close(fd[i]);fd[i]=f;
 }
 return true;
}
static bool lt_proc_pipe(int fd[2]){
 if(pipe2(fd,O_CLOEXEC)||!lt_proc_high(fd))return false;
 int flags=fcntl(fd[0],F_GETFL);
 if(flags<0||fcntl(fd[0],F_SETFL,flags|O_NONBLOCK)){lt_proc_close(&fd[0]);lt_proc_close(&fd[1]);return false;}
 return true;
}
static char *lt_proc_arg(S s){
 if(s.n>4096||memchr(s.p,0,s.n))return NULL;
 char *p=malloc(s.n+1);if(!p)return NULL;
 memcpy(p,s.p,s.n);p[s.n]=0;return p;
}
/* Poll only our own unreaped direct child's exit. Older kernels, blocked
   or unavailable pidfd_open, and descriptor exhaustion keep the waitpid
   backoff path. No signal or process identity is inferred from the fd. */
static int lt_proc_exit_fd(pid_t pid){
#ifdef SYS_pidfd_open
 return (int)syscall(SYS_pidfd_open,pid,0);
#else
 (void)pid;return -1;
#endif
}
static int64_t lt_proc_now(void){
 struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
 return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
/* Only this synchronous runner may reap its direct child. Probe ownership
   before attempting a signal; ECHILD/unknown wait failure must not signal a
   PID or group whose identity is no longer confirmed. */
static bool lt_proc_stop(pid_t pid,int *status){
 pid_t w;do{w=waitpid(pid,status,WNOHANG);}while(w<0&&errno==EINTR);
 if(w==pid)return true;
 if(w!=0)return false;
 kill(-pid,SIGKILL);kill(pid,SIGKILL);
 do{w=waitpid(pid,status,0);}while(w<0&&errno==EINTR);
 return w==pid;
}
static bool lt_proc_pump(S program,VS *args,const S *input,I deadline_ms,I max_bytes,LTProcessResult *out,S *err){
 if(!program.n||program.p[0]!='/'||!args||args->n>64||deadline_ms<1||deadline_ms>5000||max_bytes<1||max_bytes>(input?1048576:65536)||(input&&input->n>1048576))
  return lt_proc_error(err,"invalid process arguments");
 int channel[2]={-1,-1};size_t sent=0;
 char *argv[66]={0};size_t argc=args->n+1;int pipe_out[2]={-1,-1},pipe_err[2]={-1,-1};
 unsigned char *captured[2]={NULL,NULL};size_t used[2]={0,0};size_t cap=(size_t)max_bytes;
 posix_spawn_file_actions_t actions;posix_spawnattr_t attr;bool actions_ok=false,attr_ok=false;
 bool success=false,timeout=false,limited=false,spawned=false;pid_t pid=-1;int status=0,exit_fd=-1;
 const char *message="process setup failed";
 argv[0]=lt_proc_arg(program);if(!argv[0])goto cleanup;
 for(size_t i=1;i<argc;i++){argv[i]=lt_proc_arg(args->p[i-1]);if(!argv[i])goto cleanup;}
 captured[0]=malloc(cap);captured[1]=malloc(cap);if(!captured[0]||!captured[1])goto cleanup;
 if(!lt_proc_pipe(pipe_out)||!lt_proc_pipe(pipe_err))goto cleanup;
 /* A local socket pair permits per-send suppression of SIGPIPE without
    changing process signal state. Only the parent end is used for writes. */
 if(input&&(socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,channel)||
           !lt_proc_high(channel)||shutdown(channel[0],SHUT_WR)))goto cleanup;
 if(posix_spawn_file_actions_init(&actions))goto cleanup;
 actions_ok=true;
 if((input?posix_spawn_file_actions_adddup2(&actions,channel[0],0):
           posix_spawn_file_actions_addopen(&actions,0,"/dev/null",O_RDONLY,0))||
    posix_spawn_file_actions_adddup2(&actions,pipe_out[1],1)||
    posix_spawn_file_actions_adddup2(&actions,pipe_err[1],2)||
    posix_spawn_file_actions_addclosefrom_np(&actions,3))goto cleanup;
 if(posix_spawnattr_init(&attr))goto cleanup;
 attr_ok=true;
 sigset_t empty_mask,defaults;
 if(sigemptyset(&empty_mask)||sigemptyset(&defaults)||sigaddset(&defaults,SIGPIPE))goto cleanup;
 if(posix_spawnattr_setpgroup(&attr,0)||
    posix_spawnattr_setsigmask(&attr,&empty_mask)||
    posix_spawnattr_setsigdefault(&attr,&defaults)||
    posix_spawnattr_setflags(&attr,POSIX_SPAWN_SETPGROUP|POSIX_SPAWN_SETSIGMASK|POSIX_SPAWN_SETSIGDEF))goto cleanup;
 char *env[]={"PATH=/usr/bin:/bin","LANG=C.UTF-8",NULL};
 int64_t deadline=lt_proc_now();if(deadline<0)goto cleanup;deadline+=deadline_ms;
 if(posix_spawn(&pid,argv[0],&actions,&attr,argv,env)){message="process launch failed";goto cleanup;}
 lt_proc_close(&channel[0]);
 if(input&&!input->n)lt_proc_close(&channel[1]);
 spawned=true;exit_fd=lt_proc_exit_fd(pid);lt_proc_close(&pipe_out[1]);lt_proc_close(&pipe_err[1]);
 int idle_ms=1;
 while(true){
  if(pipe_out[0]<0&&pipe_err[0]<0){
   pid_t w=waitpid(pid,&status,WNOHANG);
   if(w==pid){spawned=false;success=true;break;}
   if(w<0&&errno!=EINTR){/* Status unavailable: do not signal an unconfirmed PID. */ spawned=false;message="process wait failed";goto cleanup;}
  }
  int64_t now=lt_proc_now();if(now<0)goto cleanup;
  if(now>=deadline){timeout=true;break;}
  bool idle=pipe_out[0]<0&&pipe_err[0]<0&&channel[1]<0;
  int remaining=(int)(deadline-now);
  if(!idle||exit_fd<0){
   if(remaining>20)remaining=20;
   if(idle){if(remaining>idle_ms)remaining=idle_ms;
    if(idle_ms<20)idle_ms=idle_ms<10?idle_ms*2:20;}
  }
  struct pollfd wait[4]={{pipe_out[0],POLLIN,0},{pipe_err[0],POLLIN,0},{channel[1],POLLOUT,0}, {idle?exit_fd:-1,POLLIN,0}};
  int polled=poll(wait,4,remaining);if(polled<0){if(errno==EINTR)continue;message="process poll failed";goto cleanup;}
  if(idle&&exit_fd>=0&&(wait[3].revents&(POLLNVAL|POLLERR)))lt_proc_close(&exit_fd);
  for(int i=0;i<2;i++){
   int *fd=i==0?&pipe_out[0]:&pipe_err[0];
   if(*fd<0||!wait[i].revents)continue;
   unsigned char chunk[4096];ssize_t n=read(*fd,chunk,sizeof(chunk));
   if(n<0){if(errno==EAGAIN||errno==EINTR)continue;message="process read failed";goto cleanup;}
   if(!n){lt_proc_close(fd);continue;}
   size_t available=cap-used[i], take=(size_t)n;
   if(take>available){take=available;limited=true;}
   memcpy(captured[i]+used[i],chunk,take);used[i]+=take;
  }
  if(limited)break;
  /* One bounded send per turn, after both output drains. A successful
     child may exit early without consuming the whole input. */
  if(channel[1]>=0&&wait[2].revents){
   size_t n=input->n-sent;if(n>16384)n=16384;
   ssize_t w=send(channel[1],input->p+sent,n,MSG_DONTWAIT|MSG_NOSIGNAL);
   if(w>0){sent+=(size_t)w;if(sent==input->n)lt_proc_close(&channel[1]);}
   else if(!w||errno==EPIPE||errno==ECONNRESET||errno==ENOTCONN)lt_proc_close(&channel[1]);
   else if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR){message="process input failed";goto cleanup;}
  }
 }
 if(timeout||limited){
  bool stopped=lt_proc_stop(pid,&status);
  spawned=false;
  if(!stopped){message="process wait failed";goto cleanup;}
  success=true;
 }
 if(success){
  *out=(LTProcessResult){.m_exit_code=WIFEXITED(status)?WEXITSTATUS(status):-1,
   .m_signal=WIFSIGNALED(status)?WTERMSIG(status):0,.m_timed_out=timeout,.m_output_limited=limited,
   .m_stdout=lt_copy_in(lt_region,(S){captured[0],used[0]}),.m_stderr=lt_copy_in(lt_region,(S){captured[1],used[1]})};
 }
 cleanup:
 lt_proc_close(&exit_fd);
 if(spawned){(void)lt_proc_stop(pid,&status);spawned=false;}
 lt_proc_close(&channel[0]);lt_proc_close(&channel[1]);
 if(actions_ok)posix_spawn_file_actions_destroy(&actions);
 if(attr_ok)posix_spawnattr_destroy(&attr);
 lt_proc_close(&pipe_out[0]);lt_proc_close(&pipe_out[1]);lt_proc_close(&pipe_err[0]);lt_proc_close(&pipe_err[1]);
 for(size_t i=0;i<argc;i++)free(argv[i]);
 free(captured[0]);free(captured[1]);
 if(!success)return lt_proc_error(err,message);
 return true;
}

static bool lt_process_run(S p,VS *args,I ms,I cap,LTProcessResult *out,S *err){
 return lt_proc_pump(p,args,NULL,ms,cap,out,err);
}
static bool lt_process_communicate(S p,VS *args,S data,I ms,I cap,LTProcessResult *out,S *err){
 return lt_proc_pump(p,args,&data,ms,cap,out,err);
}
