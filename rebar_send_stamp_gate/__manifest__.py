{
    "name": "Rebar Send Stamp Gate",
    "license": "LGPL-3",
    "version": "17.0.1.1.0",
    "summary": "Block quote and invoice email sends that lack a human APPROVED stamp",
    "author": "Rebar.Shop",
    "category": "Sales",
    "depends": ["sale", "account", "portal", "crm"],
    "data": [
        "security/send_stamp_groups.xml",
        "views/send_stamp_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
