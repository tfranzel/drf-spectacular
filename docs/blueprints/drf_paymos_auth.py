from drf_spectacular.extensions import OpenApiAuthenticationExtension


class PaymosWebhookAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = 'drf_paymos_auth.authentication.PaymosWebhookAuthentication'
    name = 'paymosWebhookSignature'

    def get_security_definition(self, auto_schema):
        return {
            'type': 'apiKey',
            'in': 'header',
            'name': 'X-Webhook-Signature',
            'description': (
                'Paymos HMAC-SHA256 webhook signature header in the form '
                '`t=<unix_seconds>,v1=<64_lower_hex>` computed over '
                '`"{timestamp}.{raw_body}"`.'
            ),
        }
