import requests

from .models import Product

OPEN_FOOD_FACTS_URL = 'https://world.openfoodfacts.org/api/v2/product'

class OpenFoodFactsError(Exception):
    pass

def fetch_product_by_barcode(barcode):
    url = f'{OPEN_FOOD_FACTS_URL}/{barcode}'

    params = {
        'fields': 'code,product_name,brands'
    }

    headers = {
        'User-Agent': 'Zapasio/0.1 (educational project)'
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=5
        )

        if response.status_code == 404:
            return None

        response.raise_for_status()

        data = response.json()
        if not isinstance(data, dict):
            raise OpenFoodFactsError(
                'Nieprawidłowa odpowiedź Open Food Facts.'
            )

        product = data.get('product')
        if not isinstance(product, dict):
            raise OpenFoodFactsError(
                'Nieprawidłowe dane produktu w Open Food Facts.'
            )

        name = product.get('product_name')
        brand = product.get('brands')

        if name is not None and not isinstance(name, str):
            raise OpenFoodFactsError(
                'Nieprawidłowy typ nazwy produktu.'
            )

        if brand is not None and not isinstance(brand, str):
            raise OpenFoodFactsError(
                'Nieprawidłowy typ marki produktu.'
            )

        name = (name or '').strip()[:200]
        brand = (brand or '').strip()[:100]

        if not name:
            return None

        return {
            'barcode': barcode,
            'name': name,
            'brand': brand
        }

    except requests.exceptions.RequestException as exc:
        raise OpenFoodFactsError(
            'Błąd komunikacji z Open Food Facts.'
        ) from exc

def get_product_by_barcode(barcode):
    product = Product.objects.filter(barcode=barcode).first()

    if product is not None:
        return product

    product_data = fetch_product_by_barcode(barcode)

    if product_data is None:
        return None

    product, created = Product.objects.get_or_create(
        barcode=barcode,
        defaults={
            'name': product_data['name'],
            'brand': product_data['brand']
        }
    )

    return product