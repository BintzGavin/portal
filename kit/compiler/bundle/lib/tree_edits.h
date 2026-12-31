/* Preserve destination identity, key and sibling order. Descendants never
   alias the replacement. Original jdoc_set stays scalar-only. */
static void jd_commit_edit(JDoc *d,size_t id,JDNode node){
 JDNode *at=d->p+id;
 jd_discard_index(at);
 for(size_t x=at->first;x!=JD_NONE;){size_t next=d->p[x].next;jd_invalidate(d,x);x=next;}
 node.key=at->key;node.parent=at->parent;node.next=at->next;node.depth=at->depth;
 *at=node;
}
static bool lt_jdoc_replace(JDoc *d,I id,I kind,S text,I *v,S *err){
 if(!jd_valid(d,id)||!jd_payload(kind,text))return jd_error(err,"invalid JSON replacement");
 JDNode n={.kind=kind,.first=JD_NONE,.last=JD_NONE};
 if(!jd_copy(d,text,&n.text))return jd_error(err,"JSON document limit");
 jd_commit_edit(d,(size_t)id,n);*v=id;return true;
}
static bool lt_jdoc_put(JDoc *d,I id,S key,I kind,S text,I *v,S *err){
 JDNode *parent=jd_valid(d,id);
 if(!parent||parent->kind!=1||!lt_valid_utf8(key))return jd_error(err,"expected JSON object and valid key");
 size_t x=jd_member(d,parent,key);
 if(x!=JD_NONE)return lt_jdoc_replace(d,(I)x,kind,text,v,err);
 return lt_jdoc_add(d,id,key,kind,text,v,err);
}
/* Account only new descendants and text. The existing root key is retained.
   All recoverable limits must pass before consuming document capacity. */
static bool jd_fit_tree(JDoc *s,size_t id,unsigned depth,size_t *nodes,size_t *bytes){
 const JDNode *n=s->p+id;
 if(depth>JD_MAX_DEPTH||n->text.n>*bytes)return false;
 *bytes-=n->text.n;
 for(size_t x=n->first;x!=JD_NONE;x=s->p[x].next){
  if(!*nodes||s->p[x].key.n>*bytes)return false;
  --*nodes;*bytes-=s->p[x].key.n;
  if(!jd_fit_tree(s,x,depth+1,nodes,bytes))return false;
 }
 return true;
}
/* Snapshot by index, not pointer. A destination growth may relocate the
   source node table in same-document copies. No old links change here. */
static void jd_clone_children(JDoc *d,size_t to,JDNode *parent,JDoc *s,size_t from){
 for(size_t x=s->p[from].first;x!=JD_NONE;x=s->p[x].next){
  JDNode old=s->p[x];size_t y;
  if(!jd_node(d,old.kind,old.key,old.text,parent->depth+1,&y))lt_panic("JSON copy limit invariant");
  JDNode child=d->p[y];child.parent=to;
  jd_clone_children(d,y,&child,s,x);
  d->p[y]=child;
  if(parent->last==JD_NONE)parent->first=y;else d->p[parent->last].next=y;
  parent->last=y;parent->count++;
 }
}
static bool lt_jdoc_replace_from(JDoc *d,I id,JDoc *src,I from,I *v,S *err){
 if(!jd_valid(d,id)||!jd_valid(src,from))return jd_error(err,"invalid JSON node");
 if(d==src&&id==from){*v=id;return true;}
 size_t nodes=JD_MAX_NODES-d->n,bytes=JD_MAX_TEXT-d->text_bytes;
 JDNode node={.kind=src->p[from].kind,.first=JD_NONE,.last=JD_NONE,.depth=d->p[id].depth};
 if(!jd_fit_tree(src,from,node.depth,&nodes,&bytes)||!jd_copy(d,src->p[from].text,&node.text))
  return jd_error(err,"JSON document limit");
 jd_clone_children(d,(size_t)id,&node,src,(size_t)from);
 jd_commit_edit(d,(size_t)id,node);*v=id;return true;
}
