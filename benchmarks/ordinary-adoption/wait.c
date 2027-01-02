#include <sys/types.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdio.h>
int main(int argc,char **argv){if(argc<2)return 125;pid_t child=fork();if(child<0)return 125;if(!child){execv(argv[1],argv+1);_exit(126);}int status;struct rusage r;if(wait4(child,&status,0,&r)<0)return 125;fprintf(stderr,"%ld %.6f\n",r.ru_maxrss,1000.0*(r.ru_utime.tv_sec+r.ru_stime.tv_sec)+(r.ru_utime.tv_usec+r.ru_stime.tv_usec)/1000.0);return WIFEXITED(status)?WEXITSTATUS(status):127;}
