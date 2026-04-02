"""Curated delivery datasets (golden regulatory cases, etc.)."""

GOLDEN_DATASET = [
    {
        "id": "GD-01",
        "metric": "IUS",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "standard",
            "pdcom_densification": False,
            "plq_height_m": None,
            "roof_type": "standard",
        },
        "expected": 0.25,
    },
    {
        "id": "GD-02",
        "metric": "IUS",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "THPE",
            "pdcom_densification": False,
            "plq_height_m": None,
            "roof_type": "standard",
        },
        "expected": 0.30,
    },
    {
        "id": "GD-03",
        "metric": "IUS",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "THPE",
            "pdcom_densification": True,
            "plq_height_m": None,
            "roof_type": "standard",
        },
        "expected": 0.48,
    },
    {
        "id": "GD-04",
        "metric": "IUS",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 6000,
            "energy_std": "THPE",
            "pdcom_densification": False,
            "plq_height_m": None,
            "roof_type": "standard",
        },
        "expected": 0.60,
    },
    {
        "id": "GD-05",
        "metric": "H_max_m",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "standard",
            "pdcom_densification": False,
            "plq_height_m": None,
            "roof_type": "standard",
        },
        "expected": 10.0,
    },
    {
        "id": "GD-06",
        "metric": "H_max_m",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "standard",
            "pdcom_densification": False,
            "plq_height_m": 14.0,
            "roof_type": "standard",
        },
        "expected": 14.0,
    },
    {
        "id": "GD-07",
        "metric": "H_max_m",
        "facts": {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "standard",
            "pdcom_densification": False,
            "plq_height_m": 14.0,
            "roof_type": "terrasse",
        },
        "expected": 10.0,
    },
]

__all__ = ["GOLDEN_DATASET"]
