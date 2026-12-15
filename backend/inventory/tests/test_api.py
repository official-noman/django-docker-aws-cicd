"""
API endpoint integration tests — multi-tenant SaaS.
"""

from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from customers.models import Customer
from inventory.models import GlobalProduct, StoreProduct


# ═══════════════════════════════════════════════════════════════════════════
# SYSTEM
# ═══════════════════════════════════════════════════════════════════════════
@pytest.mark.django_db
class TestSystem:
    def test_health_check_is_public(self, api_client):
        response = api_client.get(reverse("health-check"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["status"] == "healthy"
        assert response.data["checks"] == {"database": "ok", "cache": "ok"}

    def test_api_docs_available(self, api_client):
        assert api_client.get(reverse("swagger-ui")).status_code == status.HTTP_200_OK


# ═══════════════════════════════════════════════════════════════════════════
# AUTH & ONBOARDING
# ═══════════════════════════════════════════════════════════════════════════
@pytest.mark.django_db
class TestSaaSOnboarding:
    def test_register_creates_user_store_and_subscription(self, api_client):
        response = api_client.post(reverse("auth-register"), {
            "username": "shopowner1",
            "email": "shop1@example.com",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
            "store_name": "My Corner Shop",
            "currency": "BDT",
        })
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["success"] is True
        assert "tokens" in response.data["data"]
        assert response.data["data"]["store"]["name"] == "My Corner Shop"

    def test_obtain_token(self, api_client, user):
        response = api_client.post(reverse("token-obtain-pair"), {
            "username": "testuser",
            "password": "testpass123!",
        })
        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data

    def test_profile_with_store_memberships(self, owner_client):
        response = owner_client.get(reverse("auth-me"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["data"]["user"]["username"] == "testuser"

    def test_unauthenticated_rejected(self, api_client):
        response = api_client.get(reverse("storeproduct-list"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ═══════════════════════════════════════════════════════════════════════════
# DATA ISOLATION
# ═══════════════════════════════════════════════════════════════════════════
@pytest.mark.django_db
class TestDataIsolation:
    def test_cannot_see_other_store_products(self, owner_client, product, other_store_product):
        response = owner_client.get(reverse("storeproduct-list"))
        assert response.status_code == status.HTTP_200_OK
        names = [p["name"] for p in response.data["results"]]
        assert "Wireless Mouse" in names
        assert "Invisible Product" not in names

    def test_cannot_open_other_store_product(self, owner_client, other_store_product):
        url = reverse("storeproduct-detail", args=[other_store_product.id])
        assert owner_client.get(url).status_code == status.HTTP_404_NOT_FOUND

    def test_other_store_sees_only_its_products(self, other_store_client, product, other_store_product):
        response = other_store_client.get(reverse("storeproduct-list"))
        names = [p["name"] for p in response.data["results"]]
        assert names == ["Invisible Product"]


# ═══════════════════════════════════════════════════════════════════════════
# CATEGORIES
# ═══════════════════════════════════════════════════════════════════════════
@pytest.mark.django_db
class TestCategories:
    def test_owner_creates_category(self, owner_client, store):
        response = owner_client.post(reverse("category-list"), {"name": "Snacks"})
        assert response.status_code == status.HTTP_201_CREATED
        assert store.categories.filter(name="Snacks").exists()

    def test_staff_can_list_but_not_create(self, staff_client, category):
        assert staff_client.get(reverse("category-list")).status_code == status.HTTP_200_OK
        response = staff_client.post(reverse("category-list"), {"name": "Nope"})
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ═══════════════════════════════════════════════════════════════════════════
# PRODUCTS
# ═══════════════════════════════════════════════════════════════════════════
@pytest.mark.django_db
class TestProducts:
    def test_owner_creates_product_and_gets_id(self, owner_client, store, category):
        response = owner_client.post(reverse("storeproduct-list"), {
            "name": "Keyboard",
            "sku": "ELEC-010",
            "barcode": "555",
            "cost_price": "20.00",
            "selling_price": "39.99",
            "stock_quantity": 25,
            "category": str(category.id),
        })
        assert response.status_code == status.HTTP_201_CREATED
        assert "id" in response.data
        assert StoreProduct.objects.get(id=response.data["id"]).store == store

    def test_invalid_product_rejected(self, owner_client):
        response = owner_client.post(reverse("storeproduct-list"), {"name": "Bad", "selling_price": "-1"})
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_staff_can_update_stock(self, staff_client, product):
        url = reverse("storeproduct-detail", args=[product.id])
        response = staff_client.patch(url, {"stock_quantity": 200})
        assert response.status_code == status.HTTP_200_OK
        product.refresh_from_db()
        assert product.stock_quantity == 200

    def test_staff_cannot_change_price(self, staff_client, product):
        url = reverse("storeproduct-detail", args=[product.id])
        response = staff_client.patch(url, {"selling_price": "1.00"})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_cannot_create_or_delete(self, staff_client, product):
        create = staff_client.post(reverse("storeproduct-list"), {"name": "X", "selling_price": "1.00"})
        assert create.status_code == status.HTTP_403_FORBIDDEN
        delete = staff_client.delete(reverse("storeproduct-detail", args=[product.id]))
        assert delete.status_code == status.HTTP_403_FORBIDDEN

    def test_owner_deletes_product(self, owner_client, product):
        response = owner_client.delete(reverse("storeproduct-detail", args=[product.id]))
        assert response.status_code == status.HTTP_204_NO_CONTENT

    def test_local_barcode_scan(self, owner_client, product):
        url = reverse("storeproduct-scan", kwargs={"barcode": product.barcode})
        response = owner_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["data"]["name"] == "Wireless Mouse"

    def test_local_barcode_scan_not_found(self, owner_client, product):
        url = reverse("storeproduct-scan", kwargs={"barcode": "000"})
        assert owner_client.get(url).status_code == status.HTTP_404_NOT_FOUND

    def test_favorites_filter(self, owner_client, product, low_stock_product):
        low_stock_product.is_favorite = True
        low_stock_product.save()
        response = owner_client.get(reverse("storeproduct-list"), {"favorites": "true"})
        assert [p["name"] for p in response.data["results"]] == ["USB Cable"]

    def test_search(self, owner_client, product, low_stock_product):
        response = owner_client.get(reverse("storeproduct-list"), {"search": "mouse"})
        assert [p["name"] for p in response.data["results"]] == ["Wireless Mouse"]


@pytest.mark.django_db
class TestGlobalCatalog:
    def test_global_scan(self, owner_client):
        GlobalProduct.objects.create(barcode="8901", name="Coke 500ml", default_mrp=Decimal("1.20"))
        response = owner_client.get(reverse("globalproduct-scan", kwargs={"barcode": "8901"}))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["data"]["name"] == "Coke 500ml"

    def test_global_scan_not_found(self, owner_client):
        response = owner_client.get(reverse("globalproduct-scan", kwargs={"barcode": "nope"}))
        assert response.status_code == status.HTTP_404_NOT_FOUND


# ═══════════════════════════════════════════════════════════════════════════
# POS ORDERS, DUE LEDGER & DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════
@pytest.mark.django_db
class TestOrdersAndLedger:
    def _customer(self, store):
        return Customer.objects.create(store=store, name="Rahim", phone="01700000000")

    def test_cash_sale_deducts_stock(self, owner_client, product):
        response = owner_client.post(reverse("order-list"), {
            "items": [{"product_id": str(product.id), "quantity": 2}],
            "paid_amount": "59.98",
        }, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        product.refresh_from_db()
        assert product.stock_quantity == 148

    def test_credit_sale_adds_customer_due(self, owner_client, store, product):
        customer = self._customer(store)
        response = owner_client.post(reverse("order-list"), {
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "customer_id": str(customer.id),
            "paid_amount": "9.99",
        }, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        customer.refresh_from_db()
        assert customer.total_due == Decimal("20.00")

    def test_cannot_oversell(self, owner_client, low_stock_product):
        response = owner_client.post(reverse("order-list"), {
            "items": [{"product_id": str(low_stock_product.id), "quantity": 99}],
        }, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_pay_due(self, owner_client, store):
        customer = self._customer(store)
        customer.total_due = Decimal("50.00")
        customer.save()
        url = reverse("customer-pay-due", args=[customer.id])
        response = owner_client.post(url, {"amount_paid": "20.00"})
        assert response.status_code == status.HTTP_200_OK, response.data
        customer.refresh_from_db()
        assert customer.total_due == Decimal("30.00")

    def test_pay_due_more_than_owed_rejected(self, owner_client, store):
        customer = self._customer(store)
        url = reverse("customer-pay-due", args=[customer.id])
        response = owner_client.post(url, {"amount_paid": "5.00"})
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_dashboard_stats(self, owner_client, product, low_stock_product):
        owner_client.post(reverse("order-list"), {
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "paid_amount": "29.99",
        }, format="json")
        response = owner_client.get(reverse("dashboard-stats"))
        assert response.status_code == status.HTTP_200_OK
        data = response.data["data"]
        assert data["today_sales_revenue"] == pytest.approx(29.99)
        assert "USB Cable" in [p["name"] for p in data["low_stock_products"]]
        assert data["top_selling_products"][0]["product_name"] == "Wireless Mouse"
