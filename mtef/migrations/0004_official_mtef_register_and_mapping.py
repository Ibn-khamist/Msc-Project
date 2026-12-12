from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('budget', '0003_mdahistoricalcode'),
        ('mtef', '0003_mtefframework_official_source_data'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='MTEFOfficialScheduleLine',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fiscal_year', models.PositiveIntegerField()),
                ('source_fingerprint', models.CharField(max_length=64)),
                ('line_type', models.CharField(db_index=True, max_length=32)),
                ('section', models.CharField(blank=True, max_length=120)),
                ('item_label', models.CharField(blank=True, max_length=255)),
                ('sector_name', models.CharField(blank=True, max_length=255)),
                ('amount', models.DecimalField(blank=True, decimal_places=2, max_digits=24, null=True)),
                ('raw_value', models.TextField(blank=True)),
                ('unit', models.CharField(blank=True, max_length=40)),
                ('share', models.DecimalField(blank=True, decimal_places=8, max_digits=16, null=True)),
                ('source_file', models.CharField(blank=True, max_length=255)),
                ('source_sheet', models.CharField(blank=True, max_length=180)),
                ('source_cell', models.CharField(blank=True, max_length=50)),
                ('share_cell', models.CharField(blank=True, max_length=50)),
                ('is_aggregate', models.BooleanField(default=False)),
                ('requires_review', models.BooleanField(default=False)),
                ('review_note', models.TextField(blank=True)),
                ('review_status', models.CharField(choices=[('PENDING', 'Pending review'), ('VERIFIED', 'Reviewed / acknowledged'), ('REJECTED', 'Rejected from projection import')], db_index=True, default='PENDING', max_length=16)),
                ('reviewed_at', models.DateTimeField(blank=True, null=True)),
                ('reviewer_notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('framework', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='official_schedule_lines', to='mtef.mtefframework')),
                ('reviewer', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_mtef_source_lines', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['framework__start_year', 'fiscal_year', 'line_type', 'item_label', 'sector_name']},
        ),
        migrations.CreateModel(
            name='MTEFOfficialMappingRule',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mapping_type', models.CharField(choices=[('REVENUE_CODE', 'Revenue economic code'), ('SECTOR_MDA', 'Sector / MDA')], max_length=20)),
                ('source_label', models.CharField(max_length=255)),
                ('status', models.CharField(choices=[('SUGGESTED', 'Suggested — not yet confirmed'), ('CONFIRMED', 'Confirmed by administrator')], db_index=True, default='SUGGESTED', max_length=16)),
                ('suggestion_reason', models.CharField(blank=True, max_length=255)),
                ('notes', models.TextField(blank=True)),
                ('confirmed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('confirmed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='confirmed_mtef_mapping_rules', to=settings.AUTH_USER_MODEL)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='created_mtef_mapping_rules', to=settings.AUTH_USER_MODEL)),
                ('economic_code', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='mtef_official_mapping_rules', to='budget.economiccode')),
                ('framework', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='official_mapping_rules', to='mtef.mtefframework')),
                ('mda', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='mtef_official_mapping_rules', to='budget.mda')),
            ],
            options={'ordering': ['mapping_type', 'source_label']},
        ),
        migrations.CreateModel(
            name='MTEFOfficialReviewFlag',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('source_key', models.CharField(max_length=64)),
                ('category', models.CharField(default='SOURCE_QUALITY', max_length=60)),
                ('description', models.TextField()),
                ('status', models.CharField(choices=[('OPEN', 'Open'), ('ACKNOWLEDGED', 'Acknowledged — source limitation retained'), ('RESOLVED', 'Resolved with corrected source')], db_index=True, default='OPEN', max_length=16)),
                ('resolution_note', models.TextField(blank=True)),
                ('reviewed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('framework', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='official_review_flags', to='mtef.mtefframework')),
                ('reviewer', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_mtef_source_flags', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['status', 'category', 'id']},
        ),
        migrations.AddConstraint(
            model_name='mtefofficialscheduleline',
            constraint=models.UniqueConstraint(fields=('framework', 'fiscal_year', 'source_fingerprint'), name='unique_mtef_official_source_line'),
        ),
        migrations.AddIndex(
            model_name='mtefofficialscheduleline',
            index=models.Index(fields=['framework', 'fiscal_year', 'line_type'], name='mtef_o_src_year_type_idx'),
        ),
        migrations.AddIndex(
            model_name='mtefofficialscheduleline',
            index=models.Index(fields=['framework', 'review_status'], name='mtef_o_src_review_idx'),
        ),
        migrations.AddConstraint(
            model_name='mtefofficialmappingrule',
            constraint=models.UniqueConstraint(fields=('framework', 'mapping_type', 'source_label'), name='unique_mtef_official_mapping_rule'),
        ),
        migrations.AddConstraint(
            model_name='mtefofficialmappingrule',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('economic_code__isnull', True), ('mapping_type', 'SECTOR_MDA'), ('mda__isnull', False)), models.Q(('economic_code__isnull', False), ('mapping_type', 'REVENUE_CODE'), ('mda__isnull', True)), _connector='OR'), name='mtef_official_mapping_target_matches_type'),
        ),
        migrations.AddConstraint(
            model_name='mtefofficialreviewflag',
            constraint=models.UniqueConstraint(fields=('framework', 'source_key'), name='unique_mtef_official_review_flag'),
        ),
    ]
