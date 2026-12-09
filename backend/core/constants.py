class RoleCode:
    FARMER = "farmer"
    FPO = "fpo"
    AGRI_BUYER = "agri_buyer"
    INDUSTRIAL_BUYER = "industrial_buyer"
    MACHINERY_PROVIDER = "machinery_provider"
    LABOUR_PROVIDER = "labour_provider"
    SCHEME_ADMIN = "scheme_admin"
    PLATFORM_ADMIN = "platform_admin"


# (code, English name, self-service registration allowed)
ROLES = [
    (RoleCode.FARMER, "Farmer", True),
    (RoleCode.FPO, "Farmer Producer Organisation", True),
    (RoleCode.AGRI_BUYER, "Agricultural buyer", True),
    (RoleCode.INDUSTRIAL_BUYER, "Industrial buyer", True),
    (RoleCode.MACHINERY_PROVIDER, "Machinery provider", True),
    (RoleCode.LABOUR_PROVIDER, "Labour provider", True),
    (RoleCode.SCHEME_ADMIN, "Scheme administrator", False),
    (RoleCode.PLATFORM_ADMIN, "Platform administrator", False),
]

# (code, name, dimension, factor to the dimension's base unit)
UNITS = [
    ("kg", "Kilogram", "mass", "1"),
    ("quintal", "Quintal", "mass", "100"),
    ("tonne", "Tonne", "mass", "1000"),
    ("litre", "Litre", "volume", "1"),
    ("piece", "Piece", "count", "1"),
    ("acre", "Acre", "area", "4046.856422"),
    ("hectare", "Hectare", "area", "10000"),
    ("hour", "Hour", "time", "1"),
    ("day", "Day", "time", "24"),
]
