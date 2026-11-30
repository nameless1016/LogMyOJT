import re
from decimal import Decimal
from django import forms

from .models import OJTPlacement

PHONE_RE = re.compile(r'^[0-9+\-\s()]{7,20}$')


class PlacementForm(forms.ModelForm):
    class Meta:
        model = OJTPlacement
        fields = [
            'company_name',
            'company_address',
            'supervisor_name',
            'supervisor_email',
            'supervisor_phone',
            'required_hours',
            'start_date',
            'end_date',
        ]
        widgets = {
            'company_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Acme Tech Solutions'}),
            'company_address': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. 123 Innovation Way, Tech Park'}),
            'supervisor_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Engr. Maria Santos'}),
            'supervisor_email': forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'supervisor@company.com'}),
            'supervisor_phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+63 917 123 4567'}),
            'required_hours': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.5', 'min': '1', 'max': '5000'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
        }

    def clean_company_name(self):
        val = (self.cleaned_data.get('company_name') or '').strip()
        if not val:
            raise forms.ValidationError('Company name is required.')
        return val

    def clean_company_address(self):
        val = (self.cleaned_data.get('company_address') or '').strip()
        if not val:
            raise forms.ValidationError('Company address is required.')
        return val

    def clean_supervisor_name(self):
        val = (self.cleaned_data.get('supervisor_name') or '').strip()
        if not val:
            raise forms.ValidationError('Supervisor name is required.')
        return val

    def clean_supervisor_email(self):
        return (self.cleaned_data.get('supervisor_email') or '').strip()

    def clean_supervisor_phone(self):
        val = (self.cleaned_data.get('supervisor_phone') or '').strip()
        if not val:
            return ''
        if not PHONE_RE.match(val):
            raise forms.ValidationError(
                'Phone number must be 7 to 20 characters using digits, spaces, dashes, or parentheses.'
            )
        return val

    def clean_required_hours(self):
        val = self.cleaned_data.get('required_hours')
        if val is None or val < Decimal('1') or val > Decimal('5000'):
            raise forms.ValidationError('Required hours must be between 1 and 5,000.')
        return val

    def clean(self):
        cleaned = super().clean()
        start_date = cleaned.get('start_date')
        end_date = cleaned.get('end_date')
        if start_date and end_date and end_date <= start_date:
            self.add_error('end_date', 'End date must be after start date.')
        return cleaned
