# Two independent held-out graph-v1 ordinary multi-module projects.
# Create in disposable directories. Files are exact below; no benchmark-specific code.
PROJECTS={
 'invoice':{
  'main.portal':r'''use "rates.portal" as rates;
fn main()->i64{if argc()!=3{return 2;}let q:result<i64>=parse_i64(arg(1));let p:result<i64>=parse_i64(arg(2));if !is_ok(q)||!is_ok(p){return 2;}print_i64(rates::bill(value(q),value(p)));print("\n");return 0;}
''',
  'rates.portal':'''pub fn bill(quantity:i64,price:i64)->i64{return quantity*price+7;}
pub fn unused_estimate(quantity:i64)->i64{return quantity+19;}
''',
  'inputs':[(['3','11'],b'40\n'),(['0','8'],b'7\n'),(['-2','5'],b'-3\n')],
  'edit_file':'rates.portal','dead_old':'quantity+19','dead_new':'quantity+37','live_old':'quantity*price+7','live_new':'quantity*price+8'
 },
 'route':{
  'main.portal':r'''use "rules.portal" as rules;
fn main()->i64{if argc()!=3{return 2;}let a:result<i64>=parse_i64(arg(1));let b:result<i64>=parse_i64(arg(2));if !is_ok(a)||!is_ok(b){return 2;}let label:str=rules::classify(value(a),value(b));print(label);print("\n");return 0;}
''',
  'rules.portal':'''pub fn classify(distance:i64,stops:i64)->str{if distance+stops*3>20{return "long";}return "local";}
pub fn unused_metric(distance:i64)->i64{return distance*17;}
''',
  'inputs':[(['8','3'],b'local\n'),(['8','5'],b'long\n'),(['20','0'],b'local\n')],
  'edit_file':'rules.portal','dead_old':'distance*17','dead_new':'distance*23','live_old':'"long"','live_new':'"extended"'
 }
}
# Both: baseline then comment main, whitespace main, edit unused module helper,
# invalid unused module helper (return str from i64), revert invalid, live
# module edit. Baseline->each independent benign edit generated artifact exact;
# live altered output oracle invoice base+1, route long->extended.
# Also same source hit, output corruption/symlink refusal, dependency drift,
# failed compiler and no prior-output mutation, fresh subprocess session miss.
