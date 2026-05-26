# SD Invoice V4.1 PostgreSQL Full ERP Release

Included: Login, Dashboard, Company/Profile, Customer Master, Product Master, ROC, Tax Invoice, Quotation approval/convert, Proforma approval/convert, Delivery Challan option, Document Register, Ledger, GST/GSP CSV, Tally/SAP CSV, Audit Logs.

Required Environment Variables:
SECRET_KEY=sdinvoice123
DATABASE_URL=External Database URL from Render PostgreSQL

Build Command:
pip install -r requirements.txt

Start Command:
gunicorn app:app

Default Login:
Email: demo@sdinvoice.com
User ID: admin
Password: 1234
