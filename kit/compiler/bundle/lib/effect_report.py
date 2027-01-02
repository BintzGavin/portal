"""Conservative source-level transitive capability report for checked Portal.
Effects are categories, not a proof of purity, determinism, or native safety.
"""
import re
import vector_edits
import byte_ring_codegen
import gzip_encoder_codegen
import parts_codegen
import numeric_codegen
import presence
import byte_codec_codegen
from pathlib import Path

GROUPS={
 'clock': '__g_time_wall __g_time_tick',
 'wait': '__g_time_wait',
 'arguments': 'arg argc',
 'environment': 'env_get __m_intrinsic_env_get',
 'entropy': 'random_bytes __m_intrinsic_random_bytes',
 'stdio': 'print print_i64 eprint flush buffer_stdout_write __m_intrinsic_buffer_stdout_write stdin_open stdin_read_chunk stdin_read_line stdin_read_record stdin_close',
 'process_exit': 'fail',
 'local_process': 'process_run process_communicate __m_intrinsic_process_communicate',
 'file_read': 'open_input read_at __m_intrinsic_open_input __m_intrinsic_read_at buffer_read_at __m_intrinsic_buffer_read_at buffer_read_chunk __m_intrinsic_buffer_read_chunk reader_seek reader_tell __m_intrinsic_reader_seek __m_intrinsic_reader_tell __g_fault_load __g_gzip_open list_directory stat_entry csv_read read_file try_read_file try_open try_open_regular read_line read_record read_line_view read_chunk read_chunk_view reader_regular reader_close read_entry_bounded __m_intrinsic_read_entry_bounded',
 'file_write': 'stage_begin stage_write stage_write_at __m_intrinsic_stage_write_at stage_commit stage_abort writer_create writer_write writer_flush writer_close directory_create entry_move entry_unlink directory_remove entry_patch __m_intrinsic_entry_patch __m_intrinsic_directory_create __m_intrinsic_entry_move __m_intrinsic_entry_unlink __m_intrinsic_directory_remove',
 'file_transaction': 'txn_open txn_write txn_close',
 'sqlite': 'db_changes __m_intrinsic_db_changes db_open db_open_mode db_close db_exec db_prepare stmt_param_count stmt_bind_i64 stmt_bind_f64 stmt_bind_text stmt_bind_blob stmt_bind_null stmt_blob stmt_blob_size stmt_is_null stmt_step stmt_i64 stmt_f64 stmt_text stmt_reset stmt_close',
 'loopback_http': 'http_listen_on http_listen http_port http_next http_pool_next http_pool_done http_status http_method http_path http_body http_header http_reply http_reply_json http_call http_response_status http_response_body',
 'native_policy': 'policy_open policy_reload policy_eval policy_generation',
 'tasks': 'task_cancelled parallel_map parallel_read_map parallel_try_map',
 'mutable_collection': 'map_i64_i64 imap_store imap_add imap_get imap_find imap_erase imap_length imap_keys jdoc_first jdoc_next jdoc_name jdoc_parse jdoc_new jdoc_kind jdoc_text jdoc_size jdoc_at jdoc_key jdoc_get jdoc_set jdoc_replace jdoc_put jdoc_replace_from __m_intrinsic_jdoc_replace __m_intrinsic_jdoc_put __m_intrinsic_jdoc_replace_from jdoc_add jdoc_remove jdoc_serialize csv_encode buffer_new buffer_append buffer_clear buffer_byte buffer_integer buffer_write_int buffer_write_u64 buffer_write_f32 buffer_write_f64 __m_intrinsic_buffer_write_f32 __m_intrinsic_buffer_write_f64 buffer_patch __m_intrinsic_buffer_patch buffer_value buffer_take vec_i64 vec_str push_i64 push_str get_i64 get_str set_i64 len_i64 len_str sort_str map_str_i64 map_put map_insert_new map_get map_new __g_imap_new map_store map_add map_find map_erase map_keys map_keys_unordered __m_intrinsic_map_keys_unordered map_range_keys __m_intrinsic_map_range_keys map_length map_accumulate vec_new push get try_get set length same_vec try_pop try_extend try_insert try_remove try_swap_remove vec_swap sort lower_bound upper_bound',
}
PLAIN=set('__g_fault_number __g_fault_tag parse_i64 i64_text concat parse_f64 i64_to_f64 f64_to_i64 try_i64_add try_i64_sub try_i64_mul try_i64_div try_i64_mod try_i64_neg try_f64_add try_f64_sub try_f64_mul try_f64_div f64_text f64_signbit len find_byte valid_utf8 __g_uc151_nfc __g_uc151_nfd __g_uc151_nfkc __g_uc151_nfkd __g_uc151_fold __g_uc151_key __g_uc151_cluster read_u8 read_u16_le read_u16_be read_u32_le read_u32_be read_i64_le read_i64_be read_u64_le read_u64_be read_f32_le read_f32_be read_f64_le read_f64_be __m_intrinsic_read_f32_le __m_intrinsic_read_f32_be __m_intrinsic_read_f64_le __m_intrinsic_read_f64_be byte slice eq cmp is_ok value error ok err'.split())
from fixed_widths import SIGNATURES as WIDTH_SIGNATURES
PLAIN.update(WIDTH_SIGNATURES)
from float32_codegen import SIGNATURES as F32_SIGNATURES
PLAIN.update(F32_SIGNATURES)
PLAIN.update(byte_codec_codegen.OPS)
PLAIN.update(byte_codec_codegen.QUALIFIED)
PLAIN.update(numeric_codegen.OPS)
PLAIN.update(numeric_codegen.QUALIFIED)
GROUPS['mutable_collection']+=' '+' '.join(parts_codegen.COLLECTION)+' '+' '.join(byte_ring_codegen.OPS)+' '+' '.join(byte_ring_codegen.QUALIFIED)+' '+' '.join(gzip_encoder_codegen.OPS)+' '+' '.join(gzip_encoder_codegen.QUALIFIED)
import math_codegen
PLAIN.update(math_codegen.OPS)
PLAIN.update(math_codegen.QUALIFIED)
PLAIN.update(parts_codegen.TEXT)
PLAIN.update(k for k,v in parts_codegen.QUALIFIED.items() if v in parts_codegen.TEXT)
CLASS={name:effect for effect,names in GROUPS.items() for name in names.split()}
CATEGORIES=set(GROUPS)|{'curated_native','local_native','unknown','network_http'}

def report(emitter,root):
 bodies=emitter.function_bodies
 direct={n:set() for n in bodies};calls={n:set() for n in bodies};sites={n:[] for n in bodies}
 def walk(owner,node,line=None):
  if not isinstance(node,(tuple,list)):return
  line=getattr(node,'line',None) or line
  if isinstance(node,tuple) and node:
   target=node[1] if node[0] in ('call','gcall') else None
   if target is not None:
    if node[0]=='gcall' and (target in ('json_decode','json_encode','count_of','item_at','box_value') or target in presence.OPS):pass
    elif node[0]=='gcall' and target in ('freeze','group_dense','append_all','vec_filled','vec_reuse','json_append','json_encode_array','read_vector','buffer_write_vector','box_new'):
     category='mutable_collection';direct[owner].add(category);sites[owner].append((category,target,line))
    elif target in parts_codegen.QUALIFIED and parts_codegen.QUALIFIED[target] in parts_codegen.COLLECTION:
     direct[owner].add('mutable_collection');sites[owner].append(('mutable_collection',parts_codegen.QUALIFIED[target],line))
    elif target in vector_edits.QUALIFIED:
     direct[owner].add('mutable_collection');sites[owner].append(('mutable_collection',vector_edits.QUALIFIED[target],line))
    elif target in bodies:calls[owner].add(target)
    elif target in emitter.foreign:
     category='local_native' if emitter.foreign[target][0]=='local' else 'curated_native'
     direct[owner].add(category);sites[owner].append((category,target,line))
     if emitter.foreign[target][:2]==('curl','request_bytes'):
      direct[owner].add('network_http');sites[owner].append(('network_http',target,line))
     if category=='local_native':
      for t in emitter.foreign[target][2]:
       if t.startswith('__pc_sig_') and t+'_call' in bodies:calls[owner].add(t+'_call')
    elif target in CLASS:
     category=CLASS[target];direct[owner].add(category);sites[owner].append((category,'map_new' if target=='__g_imap_new' else target,line))
     if target in ('buffer_read_at','__m_intrinsic_buffer_read_at','buffer_read_chunk','__m_intrinsic_buffer_read_chunk'):
      direct[owner].add('mutable_collection');sites[owner].append(('mutable_collection',target.removeprefix('__m_intrinsic_'),line))
     if target=='map_accumulate':calls[owner].add(node[2][4][1])
     if target in ('parallel_map','parallel_read_map','parallel_try_map'):
      cb=node[2][1][1];calls[owner].add(cb)
      direct[owner].add('mutable_collection');sites[owner].append(('mutable_collection',target,line))
    elif target not in PLAIN and target not in emitter.records and target not in emitter.payload_constructors:
     direct[owner].add('unknown');sites[owner].append(('unknown',target,line))
  for child in node:walk(owner,child,line)
 for n,b in bodies.items():walk(n,b)
 inferred={n:set(v) for n,v in direct.items()}
 changed=True
 while changed:
  changed=False
  for n,edges in calls.items():
   expanded=inferred[n].union(*(inferred[e] for e in edges))
   if expanded!=inferred[n]:inferred[n]=expanded;changed=True
 def readable(n):
  n=emitter.generic_labels.get(n,n)
  return re.sub(r'__m_[0-9a-f]{24}_','',n)
 functions=[]
 for f in emitter.fs:
  n=f[0]
  functions.append({'symbol':n,'name':readable(n),'source':Path(f.source).resolve().relative_to(root).as_posix(),'line':f.line,
   'direct':sorted(direct[n]),'transitive':sorted(inferred[n]),'calls':sorted(calls[n]),
   'sites':[{'effect':e,'operation':readable(op),'line':line} for e,op,line in sites[n]]})
 entry='policy' if emitter.policy_module else 'main'
 return {'version':1,'entry':entry,'effects':sorted(inferred[entry]),'functions':functions,'scope':'checked reachable native source capability classes; not runtime isolation'}

def validate(report,allow,Error):
 if allow is None:return
 allowed=set() if allow=='none' else set(allow.split(','))
 if allowed-CATEGORIES:raise Error('unknown effect category '+','.join(sorted(allowed-CATEGORIES)))
 denied=set(report['effects'])-allowed
 if not denied:return
 # Entry transitive reachability; report only actual reachable sites.
 graph={f['symbol']:f for f in report['functions']};seen=set();pending=[report['entry']];witness={}
 while pending:
  n=pending.pop(0)
  if n in seen:continue
  seen.add(n);f=graph[n];pending.extend(f['calls'])
  for s in f['sites']:
   if s['effect'] in denied:witness.setdefault(s['effect'],f"{f['source']}:{s['line'] or f['line']} {f['name']} -> {s['operation']}")
 raise Error('effect category not allowed: '+'; '.join(f'{e} ({witness.get(e,"entry")})' for e in sorted(denied)))
