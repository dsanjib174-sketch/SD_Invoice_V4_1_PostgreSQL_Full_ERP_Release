import os, json, csv, io, urllib.parse, datetime
import pg8000
from flask import Flask, request, redirect, session, render_template_string, Response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
APP_VERSION='SD Invoice V4.1 PostgreSQL Full ERP Release'
app=Flask(__name__); app.secret_key=os.getenv('SECRET_KEY','sdinvoice123'); DATABASE_URL=os.getenv('DATABASE_URL','').strip()
def db():
    if not DATABASE_URL: raise Exception('DATABASE_URL missing')
    u=urllib.parse.urlparse(DATABASE_URL)
    return pg8000.connect(user=urllib.parse.unquote(u.username or ''), password=urllib.parse.unquote(u.password or ''), host=u.hostname, port=u.port or 5432, database=u.path.lstrip('/'), ssl_context=True)
def q(sql,params=(),fetch=False):
    con=db(); cur=con.cursor(); cur.execute(sql,params); rows=cur.fetchall() if fetch else None; cols=[d[0] for d in cur.description] if fetch and cur.description else []; con.commit(); cur.close(); con.close(); return [dict(zip(cols,r)) for r in rows] if fetch else None
def one(sql,params=()):
    r=q(sql,params,True); return r[0] if r else None
def init_db():
    tables=[
    "CREATE TABLE IF NOT EXISTS clients(id SERIAL PRIMARY KEY,company_name TEXT,email TEXT,user_id TEXT,password TEXT,gstin TEXT,pan TEXT,phone TEXT,state TEXT,state_code TEXT,address TEXT,bank_name TEXT,bank_account TEXT,bank_ifsc TEXT,payment_terms TEXT,terms_conditions TEXT,footer_text TEXT,status TEXT DEFAULT 'Active',created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS customers(id SERIAL PRIMARY KEY,client_id INTEGER,name TEXT,gstin TEXT,pan TEXT,phone TEXT,email TEXT,state TEXT,state_code TEXT,address TEXT,shipping_name TEXT,shipping_address TEXT,due_days INTEGER DEFAULT 15,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS products(id SERIAL PRIMARY KEY,client_id INTEGER,name TEXT,hsn TEXT,price NUMERIC DEFAULT 0,gst NUMERIC DEFAULT 0,unit TEXT DEFAULT 'Nos',description TEXT,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS rate_contracts(id SERIAL PRIMARY KEY,client_id INTEGER,customer_id INTEGER,product_id INTEGER,item_name TEXT,hsn TEXT,uom TEXT,approved_rate NUMERIC DEFAULT 0,gst NUMERIC DEFAULT 0,valid_from DATE,valid_to DATE,status TEXT DEFAULT 'Active')",
    "CREATE TABLE IF NOT EXISTS invoices(id SERIAL PRIMARY KEY,client_id INTEGER,invoice_type TEXT,invoice_no TEXT,invoice_date DATE,due_date DATE,customer_id INTEGER,customer_name TEXT,taxable NUMERIC DEFAULT 0,gst_amount NUMERIC DEFAULT 0,total NUMERIC DEFAULT 0,final_total NUMERIC DEFAULT 0,status TEXT DEFAULT 'Draft',converted_from_id INTEGER,delivery_challan_enabled INTEGER DEFAULT 0,delivery_challan_no TEXT,discount_amount NUMERIC DEFAULT 0,roundoff_amount NUMERIC DEFAULT 0,invoice_json TEXT,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS credit_notes(id SERIAL PRIMARY KEY,client_id INTEGER,invoice_id INTEGER,credit_note_no TEXT,credit_note_date DATE,customer_name TEXT,amount NUMERIC DEFAULT 0,reason TEXT,status TEXT DEFAULT 'Active')",
    "CREATE TABLE IF NOT EXISTS audit_logs(id SERIAL PRIMARY KEY,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,user_id TEXT,action TEXT,remarks TEXT)"]
    for s in tables: q(s)
    if not one('SELECT id FROM clients LIMIT 1'):
        q('INSERT INTO clients(company_name,email,user_id,password,gstin,pan,state,state_code,address,payment_terms,terms_conditions,footer_text) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',('Demo Client Company','demo@sdinvoice.com','admin',generate_password_hash('1234'),'24ABCDE1234F1Z5','ABCDE1234F','Gujarat','24','Ahmedabad, Gujarat','Payment via UPI / NEFT / Cash','Payment due on or before due date.\nSubject to local jurisdiction.','This invoice generated from SD Invoice portal.'))
def req(): return bool(session.get('client_id'))
def cid(): return session.get('client_id')
def money(x):
    try:return round(float(x or 0),2)
    except:return 0
def audit(a,r=''):
    try:q('INSERT INTO audit_logs(user_id,action,remarks) VALUES(%s,%s,%s)',(session.get('user',''),a,r))
    except Exception:pass
def csv_download(fn,h,rows):
    out=io.StringIO(); w=csv.writer(out); w.writerow(h); w.writerows(rows); return Response(out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':f'attachment; filename={fn}'})
CSS="""<style>body{font-family:Arial;margin:0;background:#eef4fb}header{background:#123b63;color:white;padding:18px}nav{padding:12px;background:#e7f0fb}nav a{background:#dbeafe;padding:10px 13px;border-radius:8px;text-decoration:none;margin:4px;display:inline-block;font-weight:bold;color:#00112b}section{background:white;margin:16px;padding:20px;border-radius:14px;border:1px solid #cbd5e1}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}input,select,textarea{padding:10px;border:1px solid #cbd5e1;border-radius:8px;width:100%;box-sizing:border-box}button,.btn{background:#0f3157;color:white;border:0;border-radius:8px;padding:10px 14px;text-decoration:none;display:inline-block;font-weight:bold}table{width:100%;border-collapse:collapse;margin-top:12px}th,td{border:1px solid #cbd5e1;padding:8px}th{background:#e8f0fb}.danger{background:#b91c1c}@media print{header,nav,.no-print,.btn,button{display:none!important}body{background:white}section{border:0;margin:0}}</style>"""
def page(body,**kw):
    nav=f"<header><h2>SD Invoice - {APP_VERSION}</h2><div>{session.get('user','')} | <a style='color:white' href='/logout'>Logout</a></div></header><nav><a href='/dashboard'>Dashboard</a><a href='/company'>Company/Profile</a><a href='/masters'>Masters</a><a href='/roc'>Rate Contract</a><a href='/invoices'>Invoice</a><a href='/document-register'>Document Register</a><a href='/ledger'>Ledger</a><a href='/credit-notes'>Credit Note</a><a href='/gst-gsp'>GST/GSP</a><a href='/tally-sap'>Tally/SAP</a><a href='/audit'>Audit</a></nav>"
    return render_template_string('<html><head><title>SD Invoice</title>'+CSS+'</head><body>'+nav+body+'</body></html>',**kw)
@app.before_request
def before(): init_db()
@app.route('/',methods=['GET','POST'])
def login():
    if request.method=='POST':
        c=one('SELECT * FROM clients WHERE email=%s AND user_id=%s AND status=%s',(request.form.get('email'),request.form.get('user_id'),'Active'))
        if c and check_password_hash(c['password'],request.form.get('password','')):
            session['client_id']=c['id']; session['user']=request.form.get('user_id'); audit('LOGIN','Client login'); return redirect('/dashboard')
        return '<h3>Invalid login</h3><a href="/">Back</a>'
    return render_template_string('<html><head>'+CSS+'</head><body><section><h1>SD Invoice V4.1 PostgreSQL Full ERP</h1><form method="post" class="grid" style="grid-template-columns:1fr"><input name="email" value="demo@sdinvoice.com"><input name="user_id" value="admin"><input name="password" value="1234" type="password"><button>Login</button></form><p><a href="/health">Health Check</a></p></section></body></html>')
@app.route('/logout')
def logout(): session.clear(); return redirect('/')
@app.route('/health')
def health(): return jsonify({'status':'ok','version':APP_VERSION,'database':'postgresql','driver':'pg8000'})
@app.route('/dashboard')
def dashboard():
    if not req(): return redirect('/')
    inv=one("SELECT COUNT(*) cnt, COALESCE(SUM(final_total),0) total FROM invoices WHERE client_id=%s AND invoice_type='Tax Invoice' AND status!='Cancelled'",(cid(),)); cust=one('SELECT COUNT(*) cnt FROM customers WHERE client_id=%s',(cid(),)); prod=one('SELECT COUNT(*) cnt FROM products WHERE client_id=%s',(cid(),))
    return page("<section><h2>Dashboard</h2><div class='grid'><div><b>Sales</b><h2>₹{{inv.total}}</h2></div><div><b>Invoices</b><h2>{{inv.cnt}}</h2></div><div><b>Customers</b><h2>{{cust.cnt}}</h2></div><div><b>Products</b><h2>{{prod.cnt}}</h2></div></div></section>",inv=inv,cust=cust,prod=prod)
@app.route('/company',methods=['GET','POST'])
def company():
    if not req(): return redirect('/')
    c=one('SELECT * FROM clients WHERE id=%s',(cid(),))
    if request.method=='POST':
        f=request.form; q('UPDATE clients SET company_name=%s,gstin=%s,pan=%s,phone=%s,state=%s,state_code=%s,address=%s,bank_name=%s,bank_account=%s,bank_ifsc=%s,payment_terms=%s,terms_conditions=%s,footer_text=%s WHERE id=%s',(f.get('company_name'),f.get('gstin'),f.get('pan'),f.get('phone'),f.get('state'),f.get('state_code'),f.get('address'),f.get('bank_name'),f.get('bank_account'),f.get('bank_ifsc'),f.get('payment_terms'),f.get('terms_conditions'),f.get('footer_text'),cid())); return redirect('/company')
    return page("""<section><h2>Company/Profile</h2><form method='post' class='grid'>{% for k in ['company_name','gstin','pan','phone','state','state_code','address','bank_name','bank_account','bank_ifsc','payment_terms','footer_text'] %}<input name='{{k}}' value='{{c[k] or ''}}' placeholder='{{k}}'>{% endfor %}<textarea name='terms_conditions'>{{c.terms_conditions or ''}}</textarea><button>Save</button></form></section>""",c=c)
@app.route('/masters',methods=['GET','POST'])
def masters():
    if not req(): return redirect('/')
    if request.method=='POST':
        f=request.form
        if f.get('type')=='customer': q('INSERT INTO customers(client_id,name,gstin,pan,phone,email,state,state_code,address,shipping_name,shipping_address,due_days) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',(cid(),f.get('name'),f.get('gstin'),f.get('pan'),f.get('phone'),f.get('email'),f.get('state'),f.get('state_code'),f.get('address'),f.get('shipping_name'),f.get('shipping_address'),f.get('due_days') or 15))
        if f.get('type')=='product': q('INSERT INTO products(client_id,name,hsn,price,gst,unit,description) VALUES(%s,%s,%s,%s,%s,%s,%s)',(cid(),f.get('name'),f.get('hsn'),money(f.get('price')),money(f.get('gst')),f.get('unit') or 'Nos',f.get('description')))
        return redirect('/masters')
    customers=q('SELECT * FROM customers WHERE client_id=%s ORDER BY id DESC',(cid(),),True); products=q('SELECT * FROM products WHERE client_id=%s ORDER BY id DESC',(cid(),),True)
    return page("""<section><h2>Customer Master</h2><form method='post' class='grid'><input type='hidden' name='type' value='customer'><input name='name' placeholder='Customer Name'><input name='gstin' placeholder='GSTIN'><input name='pan' placeholder='PAN'><input name='phone' placeholder='Phone'><input name='email' placeholder='Email'><input name='state' placeholder='State'><input name='state_code' placeholder='State Code'><input name='due_days' value='15'><input name='address' placeholder='Bill To'><input name='shipping_name' placeholder='Ship To Name'><input name='shipping_address' placeholder='Ship To Address'><button>Save Customer</button></form></section><section><h2>Product Master</h2><form method='post' class='grid'><input type='hidden' name='type' value='product'><input name='name' placeholder='Product/Service'><input name='hsn' placeholder='HSN/SAC'><input name='price' placeholder='Rate'><input name='gst' placeholder='GST %'><input name='unit' value='Nos'><input name='description' placeholder='Description'><button>Save Product</button></form></section><section><h2>Customers</h2><table><tr><th>Name</th><th>GSTIN</th><th>Phone</th></tr>{% for r in customers %}<tr><td>{{r.name}}</td><td>{{r.gstin}}</td><td>{{r.phone}}</td></tr>{% endfor %}</table></section><section><h2>Products</h2><table><tr><th>Name</th><th>HSN</th><th>Rate</th><th>GST</th></tr>{% for r in products %}<tr><td>{{r.name}}</td><td>{{r.hsn}}</td><td>{{r.price}}</td><td>{{r.gst}}</td></tr>{% endfor %}</table></section>""",customers=customers,products=products)
@app.route('/roc',methods=['GET','POST'])
def roc():
    if not req(): return redirect('/')
    if request.method=='POST':
        f=request.form; p=one('SELECT * FROM products WHERE id=%s AND client_id=%s',(f.get('product_id'),cid())); q('INSERT INTO rate_contracts(client_id,customer_id,product_id,item_name,hsn,uom,approved_rate,gst,valid_from,valid_to,status) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',(cid(),f.get('customer_id'),f.get('product_id'),p['name'] if p else '',p['hsn'] if p else '',p['unit'] if p else 'Nos',money(f.get('approved_rate')),money(f.get('gst') or (p['gst'] if p else 0)),f.get('valid_from') or None,f.get('valid_to') or None,'Active')); return redirect('/roc')
    customers=q('SELECT * FROM customers WHERE client_id=%s',(cid(),),True); products=q('SELECT * FROM products WHERE client_id=%s',(cid(),),True); rocs=q('SELECT * FROM rate_contracts WHERE client_id=%s ORDER BY id DESC',(cid(),),True)
    return page("""<section><h2>Rate Contract</h2><form method='post' class='grid'><select name='customer_id'>{% for x in customers %}<option value='{{x.id}}'>{{x.name}}</option>{% endfor %}</select><select name='product_id'>{% for p in products %}<option value='{{p.id}}'>{{p.name}}</option>{% endfor %}</select><input name='approved_rate' placeholder='Approved Rate'><input name='gst' placeholder='GST'><input type='date' name='valid_from'><input type='date' name='valid_to'><button>Save ROC</button></form></section><section><h2>ROC List</h2><table><tr><th>Item</th><th>Rate</th><th>GST</th><th>Status</th></tr>{% for r in rocs %}<tr><td>{{r.item_name}}</td><td>{{r.approved_rate}}</td><td>{{r.gst}}</td><td>{{r.status}}</td></tr>{% endfor %}</table></section>""",customers=customers,products=products,rocs=rocs)
@app.route('/api/rate')
def api_rate():
    roc=one("SELECT * FROM rate_contracts WHERE client_id=%s AND customer_id=%s AND product_id=%s AND status='Active' ORDER BY id DESC LIMIT 1",(cid(),request.args.get('customer_id'),request.args.get('product_id')))
    if roc: return jsonify({'name':roc['item_name'],'hsn':roc['hsn'],'unit':roc['uom'],'rate':float(roc['approved_rate']),'gst':float(roc['gst'])})
    p=one('SELECT * FROM products WHERE id=%s AND client_id=%s',(request.args.get('product_id'),cid()))
    return jsonify({'name':p['name'],'hsn':p['hsn'],'unit':p['unit'],'rate':float(p['price']),'gst':float(p['gst'])} if p else {})
@app.route('/invoices',methods=['GET','POST'])
def invoices():
    if not req(): return redirect('/')
    if request.method=='POST':
        f=request.form; cust=one('SELECT * FROM customers WHERE id=%s AND client_id=%s',(f.get('customer_id'),cid())); items=[]; taxable=gstamt=total=0
        for n in range(1,6):
            name=f.get(f'name_{n}')
            if not name: continue
            qty=money(f.get(f'qty_{n}')); rate=money(f.get(f'rate_{n}')); gst=money(f.get(f'gst_{n}')); lt=qty*rate; lg=lt*gst/100; ltot=lt+lg; taxable+=lt; gstamt+=lg; total+=ltot; items.append({'name':name,'description':f.get(f'desc_{n}'),'hsn':f.get(f'hsn_{n}'),'uom':f.get(f'uom_{n}') or 'Nos','qty':qty,'rate':rate,'gst':gst,'taxable':lt,'gst_amount':lg,'total':ltot})
        discount=money(f.get('discount_amount')); after=max(total-discount,0); final=round(after); roundoff=final-after; doc=f.get('invoice_type'); prefix={'Tax Invoice':'INV','Quotation':'QT','Proforma Invoice':'PI','Delivery Challan':'DC'}.get(doc,'INV'); count=one('SELECT COUNT(*) c FROM invoices WHERE client_id=%s',(cid(),))['c']+1; no=f.get('invoice_no') or f'{prefix}/{datetime.date.today().year}-{count:03d}'; data={'customer_name':cust['name'],'customer_gstin':cust['gstin'],'bill_to_address':cust['address'],'ship_to_address':cust['shipping_address'],'items':items,'description':f.get('description')}; status='Draft' if doc in ['Quotation','Proforma Invoice'] else 'Unpaid'
        q('INSERT INTO invoices(client_id,invoice_type,invoice_no,invoice_date,due_date,customer_id,customer_name,taxable,gst_amount,total,final_total,status,discount_amount,roundoff_amount,delivery_challan_enabled,delivery_challan_no,invoice_json) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',(cid(),doc,no,f.get('invoice_date') or datetime.date.today(),f.get('due_date') or datetime.date.today(),cust['id'],cust['name'],taxable,gstamt,total,final,status,discount,roundoff,1 if f.get('dc') else 0,'DC-'+no.replace('/','-') if f.get('dc') else '',json.dumps(data))); return redirect('/invoices')
    customers=q('SELECT * FROM customers WHERE client_id=%s',(cid(),),True); products=q('SELECT * FROM products WHERE client_id=%s',(cid(),),True); inv=q('SELECT * FROM invoices WHERE client_id=%s ORDER BY id DESC',(cid(),),True)
    return page("""<script>async function fill(n){let c=document.getElementById('customer_id').value,p=document.getElementById('product_'+n).value;if(!p)return;let r=await fetch('/api/rate?customer_id='+c+'&product_id='+p);let d=await r.json();document.getElementById('name_'+n).value=d.name||'';document.getElementById('hsn_'+n).value=d.hsn||'';document.getElementById('uom_'+n).value=d.unit||'Nos';document.getElementById('rate_'+n).value=d.rate||0;document.getElementById('gst_'+n).value=d.gst||0;}function cancelDoc(id){let r=prompt('Cancel reason');if(r)location='/invoice/cancel/'+id+'?reason='+encodeURIComponent(r)}</script><section><h2>Create Document</h2><form method='post'><div class='grid'><select name='invoice_type'><option>Tax Invoice</option><option>Quotation</option><option>Proforma Invoice</option><option>Delivery Challan</option></select><input name='invoice_no' placeholder='Auto No'><input type='date' name='invoice_date'><input type='date' name='due_date'><select id='customer_id' name='customer_id'>{% for x in customers %}<option value='{{x.id}}'>{{x.name}}</option>{% endfor %}</select><input name='description' placeholder='Description'><input name='discount_amount' value='0' placeholder='Discount'><label><input type='checkbox' name='dc'> Delivery Challan</label></div><table><tr><th>#</th><th>Product</th><th>Item</th><th>Description</th><th>HSN</th><th>UOM</th><th>Qty</th><th>Rate</th><th>GST</th></tr>{% for n in range(1,6) %}<tr><td>{{n}}</td><td><select id='product_{{n}}' onchange='fill({{n}})'><option value=''>Select</option>{% for p in products %}<option value='{{p.id}}'>{{p.name}}</option>{% endfor %}</select></td><td><input id='name_{{n}}' name='name_{{n}}'></td><td><input name='desc_{{n}}'></td><td><input id='hsn_{{n}}' name='hsn_{{n}}'></td><td><input id='uom_{{n}}' name='uom_{{n}}'></td><td><input name='qty_{{n}}' value='{% if n==1 %}1{% endif %}'></td><td><input id='rate_{{n}}' name='rate_{{n}}'></td><td><input id='gst_{{n}}' name='gst_{{n}}'></td></tr>{% endfor %}</table><button>Save</button></form></section><section><h2>Document List</h2><table><tr><th>No</th><th>Type</th><th>Date</th><th>Customer</th><th>Total</th><th>Status</th><th>Action</th></tr>{% for i in inv %}<tr><td>{{i.invoice_no}}</td><td>{{i.invoice_type}}</td><td>{{i.invoice_date}}</td><td>{{i.customer_name}}</td><td>{{i.final_total}}</td><td>{{i.status}}</td><td><a class='btn' href='/invoice/{{i.id}}' target='_blank'>Print</a> {% if i.invoice_type in ['Quotation','Proforma Invoice'] and i.status=='Draft' %}<a class='btn' href='/approve/{{i.id}}'>Approve</a>{% endif %}{% if i.invoice_type in ['Quotation','Proforma Invoice'] and i.status=='Approved' %}<a class='btn' href='/convert/{{i.id}}'>Create Invoice</a>{% endif %}<button class='danger' onclick='cancelDoc({{i.id}})'>Cancel</button></td></tr>{% endfor %}</table></section>""",customers=customers,products=products,inv=inv)
@app.route('/approve/<int:i>')
def approve(i): q('UPDATE invoices SET status=%s WHERE id=%s',('Approved',i)); return redirect('/invoices')
@app.route('/convert/<int:i>')
def convert(i):
    old=one('SELECT * FROM invoices WHERE id=%s',(i,)); no=f"INV/{datetime.date.today().year}-{one('SELECT COUNT(*) c FROM invoices WHERE client_id=%s AND invoice_type=%s',(cid(),'Tax Invoice'))['c']+1:03d}"; q('INSERT INTO invoices(client_id,invoice_type,invoice_no,invoice_date,due_date,customer_id,customer_name,taxable,gst_amount,total,final_total,status,invoice_json,converted_from_id) VALUES(%s,\'Tax Invoice\',%s,%s,%s,%s,%s,%s,%s,%s,%s,\'Unpaid\',%s,%s)',(old['client_id'],no,datetime.date.today(),datetime.date.today(),old['customer_id'],old['customer_name'],old['taxable'],old['gst_amount'],old['total'],old['final_total'],old['invoice_json'],i)); q('UPDATE invoices SET status=%s WHERE id=%s',('Converted',i)); return redirect('/invoices')
@app.route('/invoice/cancel/<int:i>')
def cancel(i): q('UPDATE invoices SET status=%s WHERE id=%s',('Cancelled',i)); return redirect('/invoices')
@app.route('/invoice/<int:i>')
def invoice_print(i):
    inv=one('SELECT * FROM invoices WHERE id=%s',(i,)); c=one('SELECT * FROM clients WHERE id=%s',(inv['client_id'],)); data=json.loads(inv['invoice_json'] or '{}')
    return page("""<section><h1>{{inv.invoice_type}}</h1><h3>{{c.company_name}}</h3><p>{{c.address}}</p><p><b>No:</b> {{inv.invoice_no}} | <b>Date:</b> {{inv.invoice_date}} | <b>Due:</b> {{inv.due_date}}</p><hr><h3>Bill To</h3><p>{{data.customer_name}}<br>{{data.bill_to_address}}<br>GSTIN: {{data.customer_gstin}}</p><p><b>Description:</b> {{data.description}}</p><table><tr><th>#</th><th>Item</th><th>Description</th><th>HSN</th><th>Qty</th><th>Rate</th><th>GST</th><th>Total</th></tr>{% for it in data['items'] %}<tr><td>{{loop.index}}</td><td>{{it.name}}</td><td>{{it.description}}</td><td>{{it.hsn}}</td><td>{{it.qty}}</td><td>{{it.rate}}</td><td>{{it.gst}}</td><td>{{it.total}}</td></tr>{% endfor %}</table><h3 style='text-align:right'>Final Payable: ₹{{inv.final_total}}</h3><pre>{{c.terms_conditions}}</pre><p>{{c.footer_text}}</p><button class='no-print' onclick='window.print()'>Print / Save PDF</button></section>""",inv=inv,c=c,data=data)
@app.route('/document-register')
def document_register():
    if not req(): return redirect('/')
    rows=q('SELECT * FROM invoices WHERE client_id=%s ORDER BY id DESC',(cid(),),True); return page("<section><h2>Document Register</h2><table><tr><th>No</th><th>Type</th><th>Customer</th><th>Total</th><th>Status</th></tr>{% for r in rows %}<tr><td>{{r.invoice_no}}</td><td>{{r.invoice_type}}</td><td>{{r.customer_name}}</td><td>{{r.final_total}}</td><td>{{r.status}}</td></tr>{% endfor %}</table></section>",rows=rows)
@app.route('/ledger')
def ledger():
    if not req(): return redirect('/')
    rows=q("SELECT * FROM invoices WHERE client_id=%s AND invoice_type='Tax Invoice' AND status!='Cancelled' ORDER BY id DESC",(cid(),),True); return page("<section><h2>Ledger</h2><table><tr><th>No</th><th>Date</th><th>Customer</th><th>Amount</th><th>Status</th></tr>{% for r in rows %}<tr><td>{{r.invoice_no}}</td><td>{{r.invoice_date}}</td><td>{{r.customer_name}}</td><td>{{r.final_total}}</td><td>{{r.status}}</td></tr>{% endfor %}</table></section>",rows=rows)
@app.route('/credit-notes')
def credit_notes():
    if not req(): return redirect('/')
    rows=q('SELECT * FROM credit_notes WHERE client_id=%s ORDER BY id DESC',(cid(),),True); return page("<section><h2>Credit Note</h2><p>Create CN from Tax Invoice only.</p><table><tr><th>CN No</th><th>Customer</th><th>Amount</th><th>Status</th></tr>{% for r in rows %}<tr><td>{{r.credit_note_no}}</td><td>{{r.customer_name}}</td><td>{{r.amount}}</td><td>{{r.status}}</td></tr>{% endfor %}</table></section>",rows=rows)
@app.route('/gst-gsp')
def gst():
    if not req(): return redirect('/')
    rows=q("SELECT * FROM invoices WHERE client_id=%s AND invoice_type='Tax Invoice' AND status!='Cancelled'",(cid(),),True); return page("<section><h2>GST/GSP Reports</h2><p><a class='btn' href='/export/gstr1.csv'>Export GSTR-1 CSV</a> <a class='btn' onclick='window.print()'>Print</a></p><table><tr><th>Invoice</th><th>Date</th><th>Customer</th><th>Taxable</th><th>GST</th><th>Total</th></tr>{% for r in rows %}<tr><td>{{r.invoice_no}}</td><td>{{r.invoice_date}}</td><td>{{r.customer_name}}</td><td>{{r.taxable}}</td><td>{{r.gst_amount}}</td><td>{{r.final_total}}</td></tr>{% endfor %}</table></section>",rows=rows)
@app.route('/tally-sap')
def tally():
    if not req(): return redirect('/')
    rows=q("SELECT * FROM invoices WHERE client_id=%s AND invoice_type='Tax Invoice' AND status!='Cancelled'",(cid(),),True); return page("<section><h2>Tally/SAP Export</h2><p><a class='btn' href='/export/tally.csv'>Export Tally CSV</a> <a class='btn' href='/export/sap.csv'>Export SAP CSV</a></p><table><tr><th>Voucher</th><th>No</th><th>Customer</th><th>Amount</th></tr>{% for r in rows %}<tr><td>Sales</td><td>{{r.invoice_no}}</td><td>{{r.customer_name}}</td><td>{{r.final_total}}</td></tr>{% endfor %}</table></section>",rows=rows)
@app.route('/export/gstr1.csv')
def export_gstr():
    rows=q("SELECT * FROM invoices WHERE client_id=%s AND invoice_type='Tax Invoice' AND status!='Cancelled'",(cid(),),True); return csv_download('gstr1.csv',['Invoice','Date','Customer','Taxable','GST','Total'],[[r['invoice_no'],r['invoice_date'],r['customer_name'],r['taxable'],r['gst_amount'],r['final_total']] for r in rows])
@app.route('/export/tally.csv')
@app.route('/export/sap.csv')
def export_accounting():
    rows=q("SELECT * FROM invoices WHERE client_id=%s AND invoice_type='Tax Invoice' AND status!='Cancelled'",(cid(),),True); return csv_download('accounting.csv',['Voucher','Invoice','Date','Customer','Amount'],[['Sales',r['invoice_no'],r['invoice_date'],r['customer_name'],r['final_total']] for r in rows])
@app.route('/audit')
def audit_page():
    rows=q('SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200',fetch=True); return page("<section><h2>Audit Logs</h2><table><tr><th>Time</th><th>User</th><th>Action</th><th>Remarks</th></tr>{% for r in rows %}<tr><td>{{r.created_at}}</td><td>{{r.user_id}}</td><td>{{r.action}}</td><td>{{r.remarks}}</td></tr>{% endfor %}</table></section>",rows=rows)
if __name__=='__main__': app.run(debug=True)
