import django_filters

from supply_chain.models import Invoice


class InvoiceFilter(django_filters.FilterSet):
    hotel = django_filters.NumberFilter(field_name="order__demand__hotel")
    shg = django_filters.NumberFilter(field_name="order__shg")
    payment_date_after = django_filters.DateFilter(field_name="payment_date", lookup_expr="gte")
    payment_date_before = django_filters.DateFilter(field_name="payment_date", lookup_expr="lte")

    class Meta:
        model = Invoice
        fields = ["status", "payment_mode"]
