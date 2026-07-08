import sys
import os
import django
from django.test import RequestFactory
import traceback

sys.path.append('d:/VAPT/VAPT_Report_Generator/backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vapt_central.settings.base')
django.setup()

from apps.reports.views import ReportExportAPIView
from rest_framework.exceptions import NotFound

old_init = NotFound.__init__
def new_init(self, *args, **kwargs):
    print("NOT FOUND RAISED AT:\n", "".join(traceback.format_stack()))
    old_init(self, *args, **kwargs)
NotFound.__init__ = new_init

rf = RequestFactory()
request = rf.post('/api/reports/12/export?format=docx')
from django.contrib.auth import get_user_model
User = get_user_model()
user = User.objects.first()
if not user:
    user = User(id=1, email='test@test.com', is_superuser=True)
request.user = user

view = ReportExportAPIView.as_view()

import io
captured = io.StringIO()
sys.stdout = captured

try:
    response = view(request, report_id=12)
    response.render()
    output = f"STATUS: {response.status_code}\nCONTENT: {response.content.decode()}\n"
except Exception as e:
    output = f"EXCEPTION: {type(e).__name__} - {str(e)}\n{traceback.format_exc()}"

sys.stdout = sys.__stdout__

with open('d:/VAPT/VAPT_Report_Generator/backend/my_test_log.txt', 'w') as f:
    f.write(captured.getvalue() + "\n" + output)
