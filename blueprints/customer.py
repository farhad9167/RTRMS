import json
from datetime import datetime
from flask import Blueprint, render_template, request, jsonify, session, current_app
from models import db, Restaurant, MenuCategory, MenuItem, DailyOffer, Order, CountryConfig
from translations import translations
from utils.printer import send_to_printer, generate_receipt
from utils.security import make_qr_token, verify_qr_token, within_radius
from utils.features import is_feature_enabled

customer_bp = Blueprint("customer", __name__)


@customer_bp.route("/r/<slug>/menu")
@customer_bp.route("/r/<slug>")
def menu(slug):
    restaurant = Restaurant.query.filter_by(slug=slug).first_or_404()
    country = CountryConfig.query.get(restaurant.country_code)

    lang = request.args.get("lang") or session.get(f"lang_{slug}") or (country.lang_primary if country else "en")
    session[f"lang_{slug}"] = lang
    text = translations.get(lang, translations["en"])

    if not restaurant.is_active():
        return render_template("customer/inactive.html", restaurant=restaurant)

    table_no = request.args.get("table", "1")

    # --- QR time-limited token ---
    qr_enabled = is_feature_enabled("qr_time_expiry", restaurant=restaurant)
    token = request.args.get("t")
    if qr_enabled:
        if not token:
            # First scan of the printed QR: issue a fresh token and redirect to a URL that carries it.
            new_token = make_qr_token(current_app.secret_key, slug, table_no)
            from flask import redirect, url_for
            return redirect(url_for("customer.menu", slug=slug, table=table_no, lang=lang, t=new_token))
        if not verify_qr_token(current_app.secret_key, slug, table_no, token, restaurant.qr_expiry_minutes or 10):
            return render_template("customer/qr_expired.html", restaurant=restaurant, table_no=table_no)

    today_dow = datetime.now().weekday()

    categories = MenuCategory.query.filter_by(restaurant_id=restaurant.id).order_by(MenuCategory.sort_order).all()
    items = MenuItem.query.filter_by(restaurant_id=restaurant.id).all()
    offers = {o.menu_item_id: o for o in DailyOffer.query.filter_by(restaurant_id=restaurant.id).all()
              if o.day_of_week is None or o.day_of_week == today_dow}

    out_of_stock_enabled = is_feature_enabled("out_of_stock_toggle", restaurant=restaurant)

    menu_data = {}
    for cat in categories:
        cat_name = cat.name_primary if lang == country.lang_primary else cat.name_secondary
        food_list = []
        for i in items:
            if i.category_id != cat.id:
                continue
            if out_of_stock_enabled and not i.in_stock:
                continue
            offer = offers.get(i.id)
            discount = offer.discount_percent if offer else 0
            final_price = round(i.price * (1 - discount / 100), 2) if discount else i.price
            food_list.append({
                "id": i.id,
                "name": i.name_primary if lang == country.lang_primary else i.name_secondary,
                "price": final_price,
                "original_price": i.price if discount else None,
                "image": i.image_url,
                "is_best_selling": i.is_best_selling or (offer.highlight_as_best_seller if offer else False),
            })
        if food_list:
            menu_data[cat_name] = food_list

    gps_check_enabled = restaurant.gps_enabled and is_feature_enabled("gps_radius_check", restaurant=restaurant)

    return render_template(
        "customer/menu.html",
        restaurant=restaurant, menu_data=menu_data, text=text, lang=lang,
        country=country, table_no=table_no, qr_token=token,
        gps_check_enabled=gps_check_enabled,
        other_lang="en" if lang != "en" else country.lang_primary,
    )


@customer_bp.route("/r/<slug>/place_order", methods=["POST"])
def place_order(slug):
    restaurant = Restaurant.query.filter_by(slug=slug).first_or_404()
    if not restaurant.is_active():
        return jsonify({"success": False, "error": "restaurant inactive"}), 403

    data = request.get_json()

    # Re-validate the QR token server-side (never trust the client alone)
    if is_feature_enabled("qr_time_expiry", restaurant=restaurant):
        token = data.get("qr_token")
        table_no_check = data.get("table_no", "1")
        if not verify_qr_token(current_app.secret_key, slug, table_no_check, token, restaurant.qr_expiry_minutes or 10):
            return jsonify({"success": False, "error": "qr_expired"}), 403

    # Re-validate GPS radius server-side
    if restaurant.gps_enabled and is_feature_enabled("gps_radius_check", restaurant=restaurant):
        lat, lng = data.get("lat"), data.get("lng")
        if lat is None or lng is None or not within_radius(restaurant, float(lat), float(lng)):
            return jsonify({"success": False, "error": "outside_radius"}), 403

    order = Order(
        restaurant_id=restaurant.id,
        items=json.dumps(data["cart"]),
        total_price=data["total"],
        table_no=data.get("table_no", "1"),
        dining_mode=data.get("dining_mode", "Eat Here"),
        status="Pending",
    )
    db.session.add(order)
    db.session.commit()

    country = CountryConfig.query.get(restaurant.country_code)
    if restaurant.kitchen_printer:
        receipt = generate_receipt(order, restaurant.name, country.currency_symbol, "KITCHEN")
        flask_app = current_app._get_current_object()
        order_id = order.id

        def _on_result(success):
            if success:
                return
            with flask_app.app_context():
                o = Order.query.get(order_id)
                if o:
                    o.print_failed = True
                    db.session.commit()

        send_to_printer(restaurant.kitchen_printer, receipt, on_result=_on_result)

    return jsonify({"success": True, "order_id": order.id})


@customer_bp.route("/r/<slug>/order/<int:order_id>/status")
def order_status(slug, order_id):
    """Lets a customer poll their own order's status from their phone."""
    restaurant = Restaurant.query.filter_by(slug=slug).first_or_404()
    if not is_feature_enabled("order_status_tracking", restaurant=restaurant):
        return jsonify({"error": "feature_disabled"}), 404
    order = Order.query.filter_by(id=order_id, restaurant_id=restaurant.id).first_or_404()
    return jsonify({"status": order.status})
