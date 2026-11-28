#!/usr/bin/env python3
"""Smart Shopping List — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`shopping`, then renders a page
or redirects. All rules (validation, purchased state, totals) live in
``shopping.py``; nothing about items is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before:
python3 shopping.py --help
"""

import os
import sys

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import shopping

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Smart Shopping List"
APP_TAGLINE = "Categorized shopping lists — tick items off as you buy them"


def parse_float_field(value: str | None) -> float | None:
    """Parse an optional float form value; ``None`` when blank."""
    value = (value or "").strip()
    if not value:
        return None
    return float(value)


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}


@app.route("/")
def index() -> str:
    """Home: stats, add form, filters and the item list."""
    list_name = request.args.get("list", "all")
    category = request.args.get("category", "all")
    purchased = request.args.get("purchased", "all")
    try:
        items = shopping.list_items(list_name, category, purchased)
        stats = shopping.list_stats(list_name)
    except shopping.ShoppingError as exc:
        flash(str(exc), "error")
        items, stats = [], {"total": 0, "purchased": 0, "remaining": 0,
                            "estimated_cost": 0.0, "remaining_cost": 0.0,
                            "by_category": {}}
    lists = shopping.list_names()
    return render_template("index.html", items=items, stats=stats,
                           lists=lists, list_name=list_name,
                           category=category, purchased=purchased,
                           categories=shopping.CATEGORIES,
                           default_list=shopping.DEFAULT_LIST)


@app.route("/add", methods=["POST"])
def add() -> str:
    """Add an item from the home form, then go back."""
    try:
        quantity = parse_float_field(request.form.get("quantity"))
        if quantity is None:
            quantity = 1
    except ValueError:
        flash("Quantity must be a number.", "error")
        return redirect(url_for("index"))
    try:
        item = shopping.add_item(
            request.form.get("name", ""), quantity,
            request.form.get("unit", ""),
            request.form.get("category", "groceries"),
            request.form.get("list_name") or shopping.DEFAULT_LIST,
            request.form.get("price") or None,
            request.form.get("note", ""))
    except shopping.ShoppingError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Added {item['name']!r} to {item['list_name']!r}.", "success")
    return redirect(url_for("index", list=item["list_name"]))


@app.route("/toggle/<int:item_id>", methods=["POST"])
def toggle(item_id: int) -> str:
    """Flip an item's purchased flag, then go back."""
    back = request.form.get("next") or url_for("index")
    try:
        item = shopping.toggle_purchased(item_id)
    except shopping.ShoppingError as exc:
        flash(str(exc), "error")
        return redirect(back)
    state = "purchased" if item["purchased"] else "back on the list"
    flash(f"{item['name']!r} marked {state}.", "success")
    return redirect(back)


@app.route("/clear", methods=["POST"])
def clear() -> str:
    """Delete all purchased items (in one list, or all), then go back."""
    list_name = request.form.get("list_name", "all")
    removed = shopping.clear_purchased(list_name)
    if removed == 0:
        flash("Nothing purchased to clear.", "error")
    else:
        flash(f"Cleared {removed} purchased item(s).", "success")
    return redirect(url_for("index", list=list_name))


@app.route("/delete/<int:item_id>", methods=["POST"])
def delete(item_id: int) -> str:
    """Delete an item, then go back to the list."""
    back = request.form.get("next") or url_for("index")
    try:
        item = shopping.delete_item(item_id)
    except shopping.ShoppingError as exc:
        flash(str(exc), "error")
        return redirect(back)
    flash(f"Deleted item [{item['id']}] {item['name']!r}.", "success")
    return redirect(back)


@app.route("/edit/<int:item_id>")
def edit_form(item_id: int) -> str:
    """Show the edit form for one item."""
    item = shopping.find_item(shopping.load_items(), item_id)
    if item is None:
        flash(f"No item with id {item_id}.", "error")
        return redirect(url_for("index"))
    return render_template("edit.html", item=item,
                           categories=shopping.CATEGORIES,
                           lists=shopping.list_names())


@app.route("/edit/<int:item_id>", methods=["POST"])
def edit(item_id: int) -> str:
    """Save an edited item, then go back to the list."""
    current = shopping.find_item(shopping.load_items(), item_id)
    if current is None:
        flash(f"No item with id {item_id}.", "error")
        return redirect(url_for("index"))
    try:
        quantity = parse_float_field(request.form.get("quantity"))
        price = request.form.get("price", "").strip()
        name = request.form.get("name", "").strip()
        unit = request.form.get("unit", "")
        category = request.form.get("category")
        list_name = request.form.get("list_name", "").strip()
        note = request.form.get("note", "")
        item, changed = shopping.update_item(
            item_id,
            name=None if name == current.get("name") else name,
            quantity=None if quantity == current.get("quantity") else quantity,
            unit=None if unit.strip() == (current.get("unit") or "") else unit,
            category=None if category == current.get("category")
            else category,
            list_name=None if list_name == current.get("list_name")
            else list_name,
            price=None if price == (
                f"{current['price']:.2f}" if current.get("price") is not None
                else "") else price,
            clear_price=not price and current.get("price") is not None,
            note=None if note.strip() == (current.get("note") or "") else note)
    except (shopping.ShoppingError, ValueError) as exc:
        flash(str(exc), "error")
        return redirect(url_for("edit_form", item_id=item_id))
    flash(f"Updated item [{item['id']}]: {', '.join(changed)}.", "success")
    return redirect(url_for("index", list=item["list_name"]))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
