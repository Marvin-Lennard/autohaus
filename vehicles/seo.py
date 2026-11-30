from django.conf import settings

from core.seo import _clean, absolute

FUEL_SCHEMA = {
    "benzin": "Gasoline", "diesel": "Diesel", "elektro": "Electricity", "hybrid": "Gasoline, Electricity",
    "hybrid_diesel": "Diesel, Electricity", "plugin_hybrid": "Gasoline, Electricity", "erdgas": "CNG",
    "autogas": "LPG", "wasserstoff": "Hydrogen",
}


def vehicle_json_ld(vehicle, images, site) -> dict:
    data = {
        "@context": "https://schema.org",
        "@type": "Car",
        "name": vehicle.full_title,
        "brand": {"@type": "Brand", "name": vehicle.make},
        "model": vehicle.model,
        "vehicleConfiguration": vehicle.variant,
        "url": absolute(vehicle.get_absolute_url()),
        "image": [absolute(i.image.url) for i in images[:6]],
        "description": (vehicle.description or "")[:500],
        "itemCondition": "https://schema.org/NewCondition" if vehicle.is_new else "https://schema.org/UsedCondition",
        "bodyType": vehicle.get_body_type_display(),
        "color": vehicle.exterior_color,
        "fuelType": FUEL_SCHEMA.get(vehicle.fuel),
        "vehicleTransmission": vehicle.get_transmission_display(),
        "numberOfDoors": vehicle.doors,
        "seatingCapacity": vehicle.seats,
        "dateVehicleFirstRegistered": vehicle.first_registration.isoformat() if vehicle.first_registration else None,
        "mileageFromOdometer": {"@type": "QuantitativeValue", "value": vehicle.mileage_km, "unitCode": "KMT"},
        "vehicleEngine": {
            "@type": "EngineSpecification",
            "enginePower": {"@type": "QuantitativeValue", "value": vehicle.power_kw, "unitCode": "KWT"}
            if vehicle.power_kw else None,
            "engineDisplacement": {"@type": "QuantitativeValue", "value": vehicle.displacement_ccm, "unitCode": "CMQ"}
            if vehicle.displacement_ccm else None,
        },
        "offers": {
            "@type": "Offer",
            "price": f"{vehicle.price:.2f}",
            "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock" if vehicle.status == "veroeffentlicht"
            else "https://schema.org/LimitedAvailability",
            "url": absolute(vehicle.get_absolute_url()),
            "seller": {"@id": settings.SITE_URL + "/#autohaus", "@type": "AutoDealer", "name": site.company_name},
        },
    }
    return _clean(data)
