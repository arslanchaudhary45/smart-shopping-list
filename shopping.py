#!/usr/bin/env python3
"""Smart Shopping List — create categorized shopping lists and mark
purchased items.

Architecture
------------
This module is the **service layer**: pure functions that own the data
and the rules (``load_items`` / ``save_items`` plus ``add_item``,
``toggle_purchased``, ``list_stats`` and friends). They raise
:class:`ShoppingError` on bad input or a missing item instead of
printing or exiting, so the command-line app and the Flask web app
(``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are thin command-line wrappers:
they turn parsed arguments into service calls and print the results.
``app.py`` does the same for HTTP requests.

Items are stored in ``items.json`` next to this file. Standard library
only. Items belong to a named list (default ``"Weekly shop"``) and a
category; marking an item purchased moves it to the bought section.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "items.json")

CATEGORIES = ("groceries", "dairy", "bakery", "fruits-vegetables",
              "meat", "household", "personal-care", "electronics", "other")
DEFAULT_LIST = "Weekly shop"


class ShoppingError(ValueError):
    """Raised when a shopping-list operation is invalid."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_items() -> list[dict]:
    """Load all shopping items from :data:`DATA_FILE`.

    Returns an empty list when the file does not exist yet, and also
    when it is corrupted (a warning is printed to stderr in that case).
    """
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {DATA_FILE} is corrupted; starting with an "
                  "empty list.", file=sys.stderr)
            return []
    return data if isinstance(data, list) else []


def save_items(items: list[dict]) -> None:
    """Persist ``items`` to :data:`DATA_FILE` as indented JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O)
# ---------------------------------------------------------------------------

def next_id(items: list[dict]) -> int:
    """Return the next free item id for ``items``."""
    return max((i["id"] for i in items), default=0) + 1


def find_item(items: list[dict], item_id: int) -> dict | None:
    """Return the item with ``item_id``, or ``None`` when missing."""
    for item in items:
        if item["id"] == item_id:
            return item
    return None


def parse_quantity(value: str | int | float) -> float:
    """Parse a quantity; it must be a positive number.

    Raises :class:`ShoppingError` on bad input.
    """
    try:
        quantity = float(value)
    except (TypeError, ValueError):
        raise ShoppingError(f"invalid quantity {value!r}: expected a number")
    if quantity <= 0:
        raise ShoppingError("Quantity must be greater than zero.")
    return quantity


def parse_price(value: str | float | None) -> float | None:
    """Parse an optional price; it must be zero or more when given.

    Raises :class:`ShoppingError` on bad input.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        price = float(value)
    except (TypeError, ValueError):
        raise ShoppingError(f"invalid price {value!r}: expected a number")
    if price < 0:
        raise ShoppingError("Price cannot be negative.")
    return round(price, 2)


def item_total(item: dict) -> float:
    """Return quantity x price for ``item`` (0 when no price given)."""
    if item.get("price") is None:
        return 0.0
    return round(item["quantity"] * item["price"], 2)


def format_item(item: dict) -> str:
    """Render one shopping item as a single line for the CLI."""
    mark = "✓" if item["purchased"] else "○"
    price = f" @ {item['price']:.2f} each" if item.get("price") is not None else ""
    note = f" — {item['note']}" if item.get("note") else ""
    return (f"[{item['id']}] {mark} {item['name']} x{item['quantity']:g} "
            f"{item.get('unit') or ''} ({item['category']}, "
            f"{item['list_name']}){price}{note}".rstrip())


# ---------------------------------------------------------------------------
# Service operations
# ---------------------------------------------------------------------------

def add_item(name: str, quantity: float = 1, unit: str = "",
             category: str = "groceries", list_name: str = DEFAULT_LIST,
             price: float | str | None = None,
             note: str = "") -> dict:
    """Add an item to a shopping list, persist it and return it.

    Raises :class:`ShoppingError` when the name or list name is blank,
    the quantity is not positive, the category is unknown, or the
    price is negative.
    """
    name = name.strip()
    if not name:
        raise ShoppingError("Name is required.")
    quantity = parse_quantity(quantity)
    if category not in CATEGORIES:
        raise ShoppingError(f"Invalid category {category!r}: expected one of "
                            f"{', '.join(CATEGORIES)}.")
    list_name = list_name.strip()
    if not list_name:
        raise ShoppingError("List name is required.")
    price = parse_price(price)
    items = load_items()
    item = {
        "id": next_id(items),
        "name": name,
        "quantity": quantity,
        "unit": unit.strip(),
        "category": category,
        "list_name": list_name,
        "price": price,
        "note": note.strip(),
        "purchased": False,
        "added": date.today().isoformat(),
    }
    items.append(item)
    save_items(items)
    return item


def list_items(list_name: str = "all", category: str = "all",
               purchased: str = "all") -> list[dict]:
    """Return items, unpurchased first then by category and name.

    ``purchased`` is ``"all"`` / ``"yes"`` / ``"no"``. Raises
    :class:`ShoppingError` on a bad filter.
    """
    if category != "all" and category not in CATEGORIES:
        raise ShoppingError(f"Invalid category {category!r}.")
    if purchased not in ("all", "yes", "no"):
        raise ShoppingError(f"Invalid purchased filter {purchased!r}: "
                            "expected all, yes or no.")
    items = load_items()
    if list_name != "all":
        items = [i for i in items if i["list_name"] == list_name]
    if category != "all":
        items = [i for i in items if i["category"] == category]
    if purchased == "yes":
        items = [i for i in items if i["purchased"]]
    elif purchased == "no":
        items = [i for i in items if not i["purchased"]]
    return sorted(items, key=lambda i: (i["purchased"], i["category"],
                                        i["name"].lower()))


def list_names() -> list[str]:
    """Return the names of all shopping lists, sorted."""
    return sorted({i["list_name"] for i in load_items()})


def list_stats(list_name: str = "all") -> dict:
    """Return ``{"total", "purchased", "remaining", "estimated_cost",
    "by_category"}`` for a list (or all lists)."""
    items = load_items()
    if list_name != "all":
        items = [i for i in items if i["list_name"] == list_name]
    by_category: dict[str, int] = {}
    for item in items:
        by_category[item["category"]] = \
            by_category.get(item["category"], 0) + 1
    return {
        "total": len(items),
        "purchased": sum(1 for i in items if i["purchased"]),
        "remaining": sum(1 for i in items if not i["purchased"]),
        "estimated_cost": round(sum(item_total(i) for i in items), 2),
        "remaining_cost": round(sum(item_total(i) for i in items
                                    if not i["purchased"]), 2),
        "by_category": dict(sorted(by_category.items(),
                                   key=lambda pair: -pair[1])),
    }


def toggle_purchased(item_id: int) -> dict:
    """Flip an item's purchased flag and return it.

    Raises :class:`ShoppingError` when the item is missing.
    """
    items = load_items()
    item = find_item(items, item_id)
    if item is None:
        raise ShoppingError(f"No item with id {item_id}.")
    item["purchased"] = not item["purchased"]
    save_items(items)
    return item


def set_purchased(item_id: int, purchased: bool) -> dict:
    """Set an item's purchased flag and return it.

    Raises :class:`ShoppingError` when the item is missing or the
    flag is already in the requested state.
    """
    items = load_items()
    item = find_item(items, item_id)
    if item is None:
        raise ShoppingError(f"No item with id {item_id}.")
    if item["purchased"] == purchased:
        state = "purchased" if purchased else "not purchased"
        raise ShoppingError(f"Item [{item_id}] is already {state}.")
    item["purchased"] = purchased
    save_items(items)
    return item


def clear_purchased(list_name: str = "all") -> int:
    """Delete all purchased items (in one list, or all) and return how
    many were removed."""
    items = load_items()
    kept = [i for i in items
            if not i["purchased"]
            or (list_name != "all" and i["list_name"] != list_name)]
    removed = len(items) - len(kept)
    save_items(kept)
    return removed


def delete_item(item_id: int) -> dict:
    """Delete an item and return it. Raises if missing."""
    items = load_items()
    item = find_item(items, item_id)
    if item is None:
        raise ShoppingError(f"No item with id {item_id}.")
    items.remove(item)
    save_items(items)
    return item


def update_item(item_id: int, name: str | None = None,
                quantity: float | None = None, unit: str | None = None,
                category: str | None = None,
                list_name: str | None = None,
                price: float | str | None = None, clear_price: bool = False,
                note: str | None = None) -> tuple[dict, list[str]]:
    """Update an item's fields and return ``(item, changed)``.

    Raises :class:`ShoppingError` when the item is missing, nothing
    changes, or a value is invalid.
    """
    items = load_items()
    item = find_item(items, item_id)
    if item is None:
        raise ShoppingError(f"No item with id {item_id}.")
    changed: list[str] = []
    if name is not None:
        name = name.strip()
        if not name:
            raise ShoppingError("Name is required.")
        item["name"] = name
        changed.append("name")
    if quantity is not None:
        item["quantity"] = parse_quantity(quantity)
        changed.append("quantity")
    if unit is not None:
        item["unit"] = unit.strip()
        changed.append("unit")
    if category is not None:
        if category not in CATEGORIES:
            raise ShoppingError(f"Invalid category {category!r}.")
        item["category"] = category
        changed.append("category")
    if list_name is not None:
        list_name = list_name.strip()
        if not list_name:
            raise ShoppingError("List name is required.")
        item["list_name"] = list_name
        changed.append("list")
    if price is not None:
        item["price"] = parse_price(price)
        changed.append("price")
    if clear_price:
        item["price"] = None
        changed.append("price cleared")
    if note is not None:
        item["note"] = note.strip()
        changed.append("note")
    if not changed:
        raise ShoppingError("Nothing to change — pass --name, --quantity, "
                            "--unit, --category, --list, --price, "
                            "--clear-price or --note.")
    save_items(items)
    return item, changed


# ---------------------------------------------------------------------------
# Command-line wrappers
# ---------------------------------------------------------------------------

def cmd_add(args: argparse.Namespace) -> int:
    """Add an item from parsed CLI arguments."""
    try:
        item = add_item(args.name, args.quantity, args.unit, args.category,
                        args.list, args.price, args.note)
    except ShoppingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Added item [{item['id']}] {item['name']!r} x{item['quantity']:g} "
          f"to {item['list_name']!r}.")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List items from parsed CLI arguments."""
    try:
        items = list_items(args.list, args.category, args.purchased)
        stats = list_stats(args.list)
    except ShoppingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not items:
        print("No items found.")
        return 0
    for item in items:
        print(format_item(item))
    print(f"{stats['remaining']} to buy, {stats['purchased']} purchased; "
          f"estimated cost of remaining: {stats['remaining_cost']:.2f}")
    return 0


def cmd_buy(args: argparse.Namespace) -> int:
    """Mark an item purchased from parsed CLI arguments."""
    try:
        item = set_purchased(args.id, True)
    except ShoppingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Bought {item['name']!r}.")
    return 0


def cmd_unbuy(args: argparse.Namespace) -> int:
    """Mark an item not purchased from parsed CLI arguments."""
    try:
        item = set_purchased(args.id, False)
    except ShoppingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Moved {item['name']!r} back to the shopping list.")
    return 0


def cmd_clear(args: argparse.Namespace) -> int:
    """Clear purchased items from parsed CLI arguments."""
    removed = clear_purchased(args.list)
    if removed == 0:
        print("Nothing purchased to clear.")
        return 0
    print(f"Cleared {removed} purchased item(s).")
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    """Delete an item from parsed CLI arguments."""
    try:
        item = delete_item(args.id)
    except ShoppingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Deleted item [{item['id']}] {item['name']!r}.")
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    """Edit an item from parsed CLI arguments."""
    try:
        item, changed = update_item(
            args.id, name=args.name, quantity=args.quantity, unit=args.unit,
            category=args.category, list_name=args.list, price=args.price,
            clear_price=args.clear_price, note=args.note)
    except ShoppingError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Updated item [{item['id']}]: {', '.join(changed)}.")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Show shopping statistics from parsed CLI arguments."""
    stats = list_stats(args.list)
    print(f"Items: {stats['total']} | to buy: {stats['remaining']} | "
          f"purchased: {stats['purchased']} | estimated total: "
          f"{stats['estimated_cost']:.2f}")
    for category, count in stats["by_category"].items():
        print(f"  {category}: {count}")
    return 0


def cmd_lists(args: argparse.Namespace) -> int:
    """List the shopping list names from parsed CLI arguments."""
    names = list_names()
    if not names:
        print("No shopping lists yet.")
        return 0
    for name in names:
        stats = list_stats(name)
        print(f"{name}: {stats['remaining']} to buy, "
              f"{stats['purchased']} purchased")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="shopping.py",
        description="Smart Shopping List — categorized shopping lists, "
                    "mark items purchased.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="Add an item to a shopping list.")
    p_add.add_argument("name", help="Item name.")
    p_add.add_argument("--quantity", type=float, default=1,
                       help="Quantity (default: 1).")
    p_add.add_argument("--unit", default="",
                       help="Unit, e.g. kg, pack, litre.")
    p_add.add_argument("--category", choices=CATEGORIES,
                       default="groceries", help="Category.")
    p_add.add_argument("--list", default=DEFAULT_LIST,
                       help="Shopping list name (default: 'Weekly shop').")
    p_add.add_argument("--price", default=None,
                       help="Price per unit (optional).")
    p_add.add_argument("--note", default="", help="Optional note.")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="List items.")
    p_list.add_argument("--list", default="all", help="Filter by list name.")
    p_list.add_argument("--category", choices=("all",) + CATEGORIES,
                        default="all", help="Filter by category.")
    p_list.add_argument("--purchased", choices=("all", "yes", "no"),
                        default="all", help="Filter by purchased state.")
    p_list.set_defaults(func=cmd_list)

    p_buy = sub.add_parser("buy", help="Mark an item as purchased.")
    p_buy.add_argument("id", type=int, help="Item id.")
    p_buy.set_defaults(func=cmd_buy)

    p_unbuy = sub.add_parser("unbuy", help="Mark an item as not purchased.")
    p_unbuy.add_argument("id", type=int, help="Item id.")
    p_unbuy.set_defaults(func=cmd_unbuy)

    p_clear = sub.add_parser("clear", help="Delete all purchased items.")
    p_clear.add_argument("--list", default="all",
                         help="Only clear one list (default: all).")
    p_clear.set_defaults(func=cmd_clear)

    p_delete = sub.add_parser("delete", help="Delete an item.")
    p_delete.add_argument("id", type=int, help="Item id.")
    p_delete.set_defaults(func=cmd_delete)

    p_edit = sub.add_parser("edit", help="Edit an item.")
    p_edit.add_argument("id", type=int, help="Item id.")
    p_edit.add_argument("--name", help="New name.")
    p_edit.add_argument("--quantity", type=float, help="New quantity.")
    p_edit.add_argument("--unit", help="New unit.")
    p_edit.add_argument("--category", choices=CATEGORIES, help="New category.")
    p_edit.add_argument("--list", help="Move to another list.")
    p_edit.add_argument("--price", help="New price per unit.")
    p_edit.add_argument("--clear-price", action="store_true",
                        help="Remove the price.")
    p_edit.add_argument("--note", help="New note.")
    p_edit.set_defaults(func=cmd_edit)

    p_stats = sub.add_parser("stats", help="Show shopping statistics.")
    p_stats.add_argument("--list", default="all",
                         help="List name (default: all lists).")
    p_stats.set_defaults(func=cmd_stats)

    p_lists = sub.add_parser("lists", help="List the shopping lists.")
    p_lists.set_defaults(func=cmd_lists)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
