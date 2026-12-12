from django.contrib import admin
from .models import ImportBatch, StagingRecord

admin.site.register(ImportBatch)
admin.site.register(StagingRecord)