from django import forms

from .models import Section


class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ['name', 'term']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. BSCS 4A'}),
            'term': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. OJT 2026'}),
        }

    def clean_name(self):
        val = (self.cleaned_data.get('name') or '').strip()
        if not val:
            raise forms.ValidationError('Section name is required.')
        return val

    def clean_term(self):
        val = (self.cleaned_data.get('term') or '').strip()
        if not val:
            raise forms.ValidationError('Term is required.')
        return val
