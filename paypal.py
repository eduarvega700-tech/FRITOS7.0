"""Cliente mínimo de PayPal REST API (credenciales solo en servidor)."""
import base64
import json
import urllib.error
import urllib.request
from flask import current_app


def _request(method, path, payload=None, access_token=None):
    base = current_app.config['PAYPAL_API_BASE'].rstrip('/')
    body = json.dumps(payload).encode('utf-8') if payload is not None else None
    headers = {'Accept': 'application/json', 'Content-Type': 'application/json'}
    if access_token:
        headers['Authorization'] = 'Bearer ' + access_token
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', errors='replace')
        current_app.logger.error('PayPal HTTP %s: %s', exc.code, detail[:1500])
        raise RuntimeError('PayPal rechazó la operación.') from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        current_app.logger.error('PayPal conexión: %s', exc)
        raise RuntimeError('No fue posible conectar con PayPal.') from exc


def token():
    client_id = current_app.config.get('PAYPAL_CLIENT_ID')
    secret = current_app.config.get('PAYPAL_CLIENT_SECRET')
    if not client_id or not secret:
        raise RuntimeError('Faltan PAYPAL_CLIENT_ID y PAYPAL_CLIENT_SECRET en las variables de entorno.')
    raw = (client_id + ':' + secret).encode('utf-8')
    auth = base64.b64encode(raw).decode('ascii')
    req = urllib.request.Request(
        current_app.config['PAYPAL_API_BASE'].rstrip('/') + '/v1/oauth2/token',
        data=b'grant_type=client_credentials',
        headers={'Authorization': 'Basic ' + auth, 'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST'
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            return json.loads(response.read().decode('utf-8'))['access_token']
    except Exception as exc:
        current_app.logger.exception('No se pudo obtener token PayPal')
        raise RuntimeError('No se pudo autenticar con PayPal. Revisa las credenciales.') from exc


def crear_orden(amount, currency, reference, return_url, cancel_url):
    """Crea la orden y pide a PayPal que redirija al cliente de vuelta a nuestro sitio."""
    access = token()
    return _request('POST', '/v2/checkout/orders', {
        'intent': 'CAPTURE',
        'purchase_units': [{
            'reference_id': str(reference),
            'description': 'Compra en FRITOS TECH',
            'amount': {'currency_code': currency, 'value': amount}
        }],
        'payment_source': {'paypal': {'experience_context': {
            'brand_name': 'FRITOS TECH', 'locale': 'es-CO',
            'user_action': 'PAY_NOW', 'shipping_preference': 'NO_SHIPPING',
            'return_url': return_url, 'cancel_url': cancel_url
        }}}
    }, access)


def enlace_pago(orden):
    """URL de PayPal a la que hay que mandar al cliente para que pague."""
    for enlace in orden.get('links') or []:
        if enlace.get('rel') in ('payer-action', 'approve') and enlace.get('href'):
            return enlace['href']
    raise RuntimeError('PayPal no devolvió el enlace para completar el pago.')


def capturar_orden(order_id):
    return _request('POST', '/v2/checkout/orders/' + order_id + '/capture', {}, token())


def consultar_orden(order_id):
    return _request('GET', '/v2/checkout/orders/' + order_id, access_token=token())
