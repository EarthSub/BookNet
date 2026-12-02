from django import forms


class BootstrapFormMixin:

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.RadioSelect, forms.CheckboxSelectMultiple)):
                continue
            if isinstance(widget, forms.CheckboxInput):
                css_class = 'form-check-input'
            elif isinstance(widget, forms.Select):
                css_class = 'form-select'
            else:
                css_class = 'form-control'
            existing = widget.attrs.get('class', '')
            widget.attrs['class'] = f'{existing} {css_class}'.strip()

    def full_clean(self):
        super().full_clean()
        if not self.is_bound:
            return
        for name in self.errors:
            field = self.fields.get(name)
            if field is not None and 'is-invalid' not in field.widget.attrs.get('class', ''):
                field.widget.attrs['class'] = f"{field.widget.attrs.get('class', '')} is-invalid".strip()


class DeleteConfirmationForm(BootstrapFormMixin, forms.Form):
    object_name = forms.CharField(label='You are about to delete', disabled=True, required=False)
