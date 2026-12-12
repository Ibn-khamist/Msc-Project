from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('budget', '0003_mdahistoricalcode'),
        ('imports', '0003_importbatch_blank_rows'),
    ]

    def populate_existing_years(apps, schema_editor):
        ImportBatch = apps.get_model('imports', 'ImportBatch')
        FiscalYear = apps.get_model('budget', 'FiscalYear')
        years = {fy.year: fy for fy in FiscalYear.objects.filter(year__in=[2025, 2026])}
        for batch in ImportBatch.objects.all():
            title = (batch.title or '').lower()
            if '2025' in title and 2025 in years:
                batch.fiscal_year_id = years[2025].pk
                batch.save(update_fields=['fiscal_year'])
            elif '2026' in title and 2026 in years:
                batch.fiscal_year_id = years[2026].pk
                batch.save(update_fields=['fiscal_year'])

    operations = [
        migrations.AddField(
            model_name='importbatch',
            name='fiscal_year',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='import_batches',
                to='budget.fiscalyear',
            ),
        ),
        migrations.RunPython(populate_existing_years, migrations.RunPython.noop),
    ]
