"""Every Vinted page element the bots touch, in ONE place.

Vinted changes its site without notice. When an action breaks, run
`python -m vinted_agents doctor` to see which keys no longer match, then fix them here.
Each key holds a list of candidates and the first one that matches is used.
"""

SELECTORS: dict[str, list[str]] = {
    # --- logged-in check ---
    "logged_in_marker": ['[data-testid="header--user-menu"]', '[data-testid="user-menu-button"]', 'a[href="/inbox"]'],

    # --- new listing form (/items/new) ---
    "photo_input": ['input[type="file"][accept*="image"]', 'input[type="file"]'],
    "title_input": ['[data-testid="title--input"]', 'input[name="title"]'],
    "description_input": ['[data-testid="description--input"]', 'textarea[name="description"]'],
    "category_field": ['[data-testid="catalog-select-dropdown-input"]', 'input[name="category"]'],
    "brand_field": ['[data-testid="brand-select-dropdown-input"]', 'input[name="brand"]'],
    "brand_search": ['[data-testid="brand-search--input"]', 'input[placeholder*="brand" i]'],
    "size_field": ['[data-testid="size-select-dropdown-input"]', 'input[name="size"]'],
    "condition_field": ['[data-testid="condition-select-dropdown-input"]', 'input[name="status"]'],
    "color_field": ['[data-testid="color-select-dropdown-input"]', 'input[name="color"]'],
    "price_input": ['[data-testid="price-input--input"]', 'input[name="price"]'],
    "upload_submit": ['[data-testid="upload-form-save-button"]', 'button[type="submit"]:has-text("Upload")'],

    # --- conversations (/inbox/<id>) ---
    "message_input": ['[data-testid="conversation-message-input"]', 'textarea[placeholder*="message" i]', "textarea"],
    "message_send": ['[data-testid="conversation-send-button"]', 'button[type="submit"]:has-text("Send")'],
    "offer_accept": ['[data-testid="offer-accept-button"]', 'button:has-text("Accept")'],
    "offer_decline": ['[data-testid="offer-decline-button"]', 'button:has-text("Decline")'],
    "offer_counter": ['[data-testid="offer-counter-button"]', 'button:has-text("Offer your price")', 'button:has-text("Counter")'],
    "offer_price_input": ['[data-testid="offer-price-input--input"]', 'input[name="price"]'],
    "offer_submit": ['[data-testid="offer-submit-button"]', 'button:has-text("Send offer")', 'button:has-text("Offer")'],

    # --- item page (/items/<id>) ---
    "item_edit_button": ['[data-testid="item-edit-button"]', 'a:has-text("Edit listing")'],
    "edit_save_button": ['[data-testid="upload-form-save-button"]', 'button:has-text("Save")'],
}

# Pages the doctor command checks (path, keys expected on that page)
DOCTOR_PAGES = [
    ("/", ["logged_in_marker"]),
    ("/items/new", ["photo_input", "title_input", "description_input", "category_field",
                    "brand_field", "size_field", "condition_field", "price_input", "upload_submit"]),
]

# Vinted's condition labels (US site)
CONDITIONS = ["New with tags", "New without tags", "Very good", "Good", "Satisfactory"]
