from django.contrib import admin

from . import models

for m in (models.Role, models.Unit, models.User, models.FarmerProfile, models.Farm, models.FPO,
          models.FPOMembership, models.AuditLog):  # fmt: skip
    admin.site.register(m)
