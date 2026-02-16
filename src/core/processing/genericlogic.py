def generic_logics(pdf_data, classification_type, organization_code=None):
    import re
    if pdf_data["items_details"]:
        delete_item = []

        # Skip dimension filtering for VC - page-by-page extraction may not have dimensions on all items
        # Continuation pages often don't repeat dimensions for each line item
        skip_dimension_filter = organization_code and organization_code.lower() == "vc"

        if not skip_dimension_filter:
            # Count the number of items with dimensions
            if_dimensions: bool = any(
                1 for ii in pdf_data["items_details"] if ii.get("length") or ii.get("width") or ii.get("height"))

            if if_dimensions:
                # Mark items with no dimensions for deletion
                delete_item = [indexx for indexx, ii in enumerate(pdf_data["items_details"]) if
                               not (ii.get("length") or ii.get("width") or ii.get("height"))]

            # Remove only marked items if dimensions exist as per rules
            if delete_item:
                for dd in sorted(delete_item, reverse=True):
                    del pdf_data["items_details"][dd]

    if classification_type == "Delivery Order":
        pdf_data["stops"] = [stop for stop in pdf_data["stops"] if stop["stop_num"] != 1]
    elif classification_type == "Pickup Order":
        pdf_data["stops"] = [stop for stop in pdf_data["stops"] if stop["stop_num"] != 2]

    if pdf_data['weight_unit'] and pdf_data['weight_unit'].lower() in ('kg', 'kgs', 'k', 'k q', 'kq'):
        weight_str = str(float(pdf_data['weight']))
        match = re.search(r"[-+]?\d*\.?\d+", weight_str)
        if match:
            weight_kg = float(match.group())
            pdf_data['weight'] = str(round(weight_kg * 2.2046, 2))  # Perform multiplication
            pdf_data["weight_unit"] = "L"
    if pdf_data["items_details"]:
        for items in pdf_data["items_details"]:
            items["uom"] = items.get("weight_qualifier")
    # print(pdf_data["items_details"])
    if pdf_data['items_details']:
        for i in pdf_data['items_details']:
            if i.get('uom') and i.get('weight'):
                if type(i.get("weight")) == list:
                    i["weight"] = i["weight"][0]
                if i.get('uom', '').lower() in ('kg', 'kgs', 'k', 'k q', 'kq'):
                    load_weight = round(float(i["weight"]) * 2.2046, 2)
                    i['weight'] = str(load_weight)
                    i["uom"] = "L"
            elif i.get('weight') and not i.get("uom"):
                i["uom"] = "L"



    if pdf_data['items_details']:
        item = pdf_data["items_details"]
        for i in pdf_data["stops"]:
            i["items"] = item

    pdf_data.pop("items_details")
    #Fallback sourceFrom to "API" if it's not already set to "email"
    if pdf_data.get("source_from") != "EMAIL":
        pdf_data["source_from"] = "API"
    pdf_data["transaction_id"] = 0
    pdf_data["customer_identifier"] = "ABLE_AI"
    # pdf_data["shipper_code"] = "EXX-H"
    # pdf_data["account_code"] = "EXX-H"
    #pdf_data["carrier_code"] = "CNDELIVERIESLLC"
    pdf_data["purpose_code"] = "00"
    pdf_data["purpose_description"] = "CREATE"
    pdf_data["shipment_id"] = None
    pdf_data["equipment_number"] = None
    pdf_data["total_pieces_of_equipment"] = 0
    pdf_data["equip_length"] = None

    return pdf_data
