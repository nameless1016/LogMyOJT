from decimal import Decimal
from django import forms
from django.utils import timezone

from .models import TimeLog
from .services import calculate_hours


class TimeLogForm(forms.Form):
    log_date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
    )
    time_in = forms.TimeField(
        widget=forms.TimeInput(attrs={'type': 'time', 'class': 'form-input'}),
    )
    time_out = forms.TimeField(
        widget=forms.TimeInput(attrs={'type': 'time', 'class': 'form-input'}),
    )
    break_minutes = forms.IntegerField(
        min_value=0,
        max_value=240,
        required=False,
        initial=0,
        widget=forms.NumberInput(attrs={'class': 'form-input', 'min': '0', 'max': '240'}),
    )
    note = forms.CharField(
        max_length=1000,
        required=False,
        widget=forms.Textarea(
            attrs={
                'class': 'form-input',
                'rows': 3,
                'maxlength': '1000',
                'placeholder': 'Tasks completed today (e.g. backend API endpoints, daily standup)...',
            }
        ),
    )

    def __init__(self, *args, placement=None, instance=None, **kwargs):
        self.placement = placement
        self.instance = instance
        if instance is not None and 'initial' not in kwargs:
            existing_note = ''
            try:
                existing_note = instance.activity_note.description
            except Exception:
                existing_note = ''
            kwargs['initial'] = {
                'log_date': instance.log_date,
                'time_in': instance.time_in,
                'time_out': instance.time_out,
                'break_minutes': instance.break_minutes,
                'note': existing_note,
            }
        super().__init__(*args, **kwargs)

    def clean_break_minutes(self):
        val = self.cleaned_data.get('break_minutes')
        if val is None:
            return 0
        if val < 0 or val > 240:
            raise forms.ValidationError('Break minutes must be between 0 and 240.')
        return val

    def clean_note(self):
        return (self.cleaned_data.get('note') or '').strip()

    def clean(self):
        cleaned = super().clean()
        log_date = cleaned.get('log_date')
        time_in = cleaned.get('time_in')
        time_out = cleaned.get('time_out')
        break_minutes = cleaned.get('break_minutes')
        if break_minutes is None:
            break_minutes = 0
            cleaned['break_minutes'] = 0

        if log_date:
            today = timezone.localdate()
            if log_date > today:
                self.add_error('log_date', 'Log date cannot be in the future.')
            elif self.placement and (
                log_date < self.placement.start_date or log_date > self.placement.end_date
            ):
                self.add_error(
                    'log_date',
                    f'Log date must be within your placement dates ({self.placement.start_date} to {self.placement.end_date}).',
                )

            if self.placement:
                dup_qs = TimeLog.objects.filter(placement=self.placement, log_date=log_date)
                if self.instance is not None:
                    dup_qs = dup_qs.exclude(pk=self.instance.pk)
                if dup_qs.exists():
                    self.add_error(
                        'log_date',
                        f'A time log entry already exists for {log_date}. Please edit that entry instead.',
                    )

        if time_in and time_out:
            if time_out <= time_in:
                self.add_error('time_out', 'Time out must be after time in.')
            else:
                try:
                    net_hours = calculate_hours(time_in, time_out, break_minutes)
                except ValueError as exc:
                    self.add_error(None, str(exc))
                else:
                    if net_hours < Decimal('0.25') or net_hours > Decimal('16.00'):
                        self.add_error(
                            None,
                            'Net worked hours must be between 0.25 and 16.00 hours.',
                        )

        return cleaned
