{
    "name": "Rebar Send Stamp Gate",
    "license": "LGPL-3",
    "version": "17.0.2.0.0",
    "summary": "Block quote and invoice email sends that lack the two human stamps (QC, then send)",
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
