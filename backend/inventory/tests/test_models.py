"""
Unit tests for inventory models — multi-tenant.
"""

from decimal import Decimal

import pytest

from inventory.models import Category, GlobalProduct, StoreProduct


@pytest.mark.django_db
class TestCategoryModel:
    def test_create_category(self, store):
        cat = Category.objects.create(store=store, name="Books", description="All books")
        assert cat.name == "Books"
        assert cat.slug == "books"
        assert str(cat) == "Books"

    def test_slug_auto_generation(self, store):
        cat = Category.objects.create(store=store, name="Home & Garden")
        assert cat.slug == "home-garden"

    def test_products_relation(self, category, product):
        assert list(category.products.all()) == [product]

    def test_unique_slug_per_store(self, store):
        Category.objects.create(store=store, name="Food", slug="food")
        with pytest.raises(Exception):
            Category.objects.create(store=store, name="Food Dup", slug="food")

    def test_same_slug_different_stores(self, store, another_store):
        a = Category.objects.create(store=store, name="Food")
        b = Category.objects.create(store=another_store, name="Food")
        assert a.slug == b.slug == "food"


@pytest.mark.django_db
class TestGlobalProductModel:
    def test_str(self):
        gp = GlobalProduct.objects.create(barcode="8901234567890", name="Coke 500ml", default_mrp=Decimal("1.20"))
        assert str(gp) == "Coke 500ml (8901234567890)"

    def test_barcode_unique(self):
        GlobalProduct.objects.create(barcode="111", name="A")
        with pytest.raises(Exception):
            GlobalProduct.objects.create(barcode="111", name="B")


@pytest.mark.django_db
class TestStoreProductModel:
    def test_create_product(self, product):
        product.refresh_from_db()
        assert product.name == "Wireless Mouse"
        assert product.sku == "ELEC-001"
        assert product.selling_price == Decimal("29.99")
        assert product.cost_price == Decimal("15.00")
        assert product.stock_quantity == 150

    def test_str_representation(self, product):
        assert str(product) == "Wireless Mouse"

    def test_is_low_stock_false(self, product):
        assert product.is_low_stock is False

    def test_is_low_stock_true(self, low_stock_product):
        assert low_stock_product.is_low_stock is True

    def test_out_of_stock_is_low_stock(self, out_of_stock_product):
        assert out_of_stock_product.is_low_stock is True

    def test_store_relationship(self, product, store):
        assert product.store == store
        assert product in store.products.all()

    def test_links_to_global_product(self, store):
        gp = GlobalProduct.objects.create(barcode="999", name="Global Item")
        p = StoreProduct.objects.create(
            store=store, global_product=gp, name="Global Item", barcode="999", selling_price=Decimal("2.00")
        )
        assert p.global_product == gp
