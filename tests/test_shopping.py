"""Unit tests for the Smart Shopping List service layer (shopping.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``shopping.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``items.json``.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

import shopping


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(shopping, "DATA_FILE", str(tmp_path / "items.json"))


def test_add_item_defaults():
    """A new item is unpurchased, in the default list, priced None."""
    item = shopping.add_item("Milk")
    assert item["id"] == 1
    assert item["name"] == "Milk"
    assert item["quantity"] == 1
    assert item["category"] == "groceries"
    assert item["list_name"] == "Weekly shop"
    assert item["price"] is None
    assert item["purchased"] is False
    assert item["added"] == date.today().isoformat()


def test_add_item_with_price_and_unit():
    """Quantity, unit, category, list and price are stored."""
    item = shopping.add_item("Rice", 5, "kg", "groceries", "Monthly shop",
                             price=220, note="Basmati")
    assert item["quantity"] == 5 and item["unit"] == "kg"
    assert item["list_name"] == "Monthly shop"
    assert shopping.item_total(item) == 1100.0


def test_add_item_rejects_bad_input():
    """Blank names/lists, bad quantities, categories and prices fail."""
    with pytest.raises(shopping.ShoppingError, match="Name is required"):
        shopping.add_item("   ")
    with pytest.raises(shopping.ShoppingError, match="Quantity must be"):
        shopping.add_item("X", 0)
    with pytest.raises(shopping.ShoppingError, match="Quantity must be"):
        shopping.add_item("X", -1)
    with pytest.raises(shopping.ShoppingError, match="invalid quantity"):
        shopping.add_item("X", "abc")
    with pytest.raises(shopping.ShoppingError, match="Invalid category"):
        shopping.add_item("X", category="nope")
    with pytest.raises(shopping.ShoppingError, match="List name is required"):
        shopping.add_item("X", list_name="  ")
    with pytest.raises(shopping.ShoppingError, match="Price cannot be"):
        shopping.add_item("X", price=-5)


def test_list_filters_and_order():
    """List, category and purchased filters work; unpurchased first."""
    shopping.add_item("Milk", category="dairy")
    shopping.add_item("Bread", category="bakery")
    shopping.add_item("Soap", category="personal-care",
                      list_name="Monthly shop")
    shopping.toggle_purchased(2)
    items = shopping.list_items()
    assert [i["id"] for i in items] == [1, 3, 2]  # purchased last
    assert [i["id"] for i in shopping.list_items("Monthly shop")] == [3]
    assert [i["id"] for i in shopping.list_items(category="dairy")] == [1]
    assert [i["id"] for i in shopping.list_items(purchased="yes")] == [2]
    assert [i["id"] for i in shopping.list_items(purchased="no")] == [1, 3]
    with pytest.raises(shopping.ShoppingError, match="Invalid category"):
        shopping.list_items(category="nope")
    with pytest.raises(shopping.ShoppingError, match="Invalid purchased"):
        shopping.list_items(purchased="maybe")


def test_list_names_and_stats():
    """List names are sorted; stats count and cost correctly."""
    shopping.add_item("Milk", 2, price=180, category="dairy")
    shopping.add_item("Bread", price=120, category="bakery")
    shopping.add_item("Soap", category="personal-care",
                      list_name="Monthly shop")
    shopping.toggle_purchased(1)
    assert shopping.list_names() == ["Monthly shop", "Weekly shop"]
    stats = shopping.list_stats()
    assert stats["total"] == 3
    assert stats["purchased"] == 1 and stats["remaining"] == 2
    assert stats["estimated_cost"] == 480.0
    assert stats["remaining_cost"] == 120.0
    assert stats["by_category"] == {"dairy": 1, "bakery": 1,
                                     "personal-care": 1}
    monthly = shopping.list_stats("Monthly shop")
    assert monthly["total"] == 1 and monthly["remaining"] == 1


def test_toggle_and_set_purchased():
    """Toggling flips; setting the same state is an error."""
    shopping.add_item("Milk")
    item = shopping.toggle_purchased(1)
    assert item["purchased"] is True
    item = shopping.toggle_purchased(1)
    assert item["purchased"] is False
    with pytest.raises(shopping.ShoppingError, match="No item with id 9"):
        shopping.toggle_purchased(9)
    shopping.set_purchased(1, True)
    with pytest.raises(shopping.ShoppingError, match="already purchased"):
        shopping.set_purchased(1, True)
    shopping.set_purchased(1, False)
    with pytest.raises(shopping.ShoppingError, match="already not purchased"):
        shopping.set_purchased(1, False)


def test_clear_purchased():
    """Clearing removes purchased items, optionally in one list only."""
    shopping.add_item("Milk")
    shopping.add_item("Bread")
    shopping.add_item("Soap", list_name="Monthly shop")
    shopping.toggle_purchased(1)
    shopping.toggle_purchased(3)
    assert shopping.clear_purchased("Weekly shop") == 1
    assert [i["id"] for i in shopping.load_items()] == [2, 3]
    assert shopping.clear_purchased() == 1
    assert [i["id"] for i in shopping.load_items()] == [2]
    assert shopping.clear_purchased() == 0


def test_delete_and_update():
    """Delete removes; update changes only given fields."""
    shopping.add_item("Milk", price=180)
    item, changed = shopping.update_item(1, name="Low-fat milk",
                                         quantity=2, price="200")
    assert item["name"] == "Low-fat milk" and item["quantity"] == 2
    assert item["price"] == 200.0
    assert changed == ["name", "quantity", "price"]
    item, changed = shopping.update_item(1, clear_price=True)
    assert item["price"] is None
    deleted = shopping.delete_item(1)
    assert deleted["name"] == "Low-fat milk"
    assert shopping.load_items() == []
    with pytest.raises(shopping.ShoppingError, match="No item with id 1"):
        shopping.delete_item(1)
    shopping.add_item("Same")
    with pytest.raises(shopping.ShoppingError, match="Nothing to change"):
        shopping.update_item(1)


def test_load_items_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted items.json starts empty instead of crashing."""
    bad_file = tmp_path / "items.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(shopping, "DATA_FILE", str(bad_file))
    assert shopping.load_items() == []


def test_save_and_load_round_trip():
    """Saved items load back exactly."""
    shopping.add_item("Round trip", note="test")
    stored = json.loads(open(shopping.DATA_FILE, encoding="utf-8").read())
    assert stored[0]["note"] == "test"
    assert shopping.load_items()[0]["name"] == "Round trip"
