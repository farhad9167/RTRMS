from flask import Blueprint, render_template, request
from models import Restaurant, CountryConfig, PlatformReview, PlatformSettings
from datetime import date

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def landing():
    country_filter = request.args.get("country")
    q = Restaurant.query.filter_by(subscription_status="active")
    if country_filter:
        q = q.filter_by(country_code=country_filter)
    restaurants = q.all()

    for r in restaurants:
        r.reviews = PlatformReview.query.filter_by(restaurant_id=r.id).order_by(PlatformReview.created_at.desc()).all()
        r.avg_rating = round(sum(rv.rating for rv in r.reviews) / len(r.reviews), 1) if r.reviews else None
        r.running_days = (date.today() - r.created_at.date()).days

    countries = CountryConfig.query.all()
    settings = {s.key: s.value for s in PlatformSettings.query.all()}
    return render_template("public/landing.html", restaurants=restaurants, countries=countries,
                            selected_country=country_filter, settings=settings)
