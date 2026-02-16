def classify_doc(organization_code: None, pdf_data: None, account_name: None, account_code: None, pdf_text: None, classification_type: None):

    # Visual Comfort should be delivery documents
    if organization_code == "VC":
        pdf_data['company_name'] = pdf_data['stops'][0]['name'] if pdf_data["stops"][0]['stop_num'] == 1 else None
        classification_type = "Delivery Order"

    # VFM Classification Rules
    if organization_code == "VFM" and "pegasus" in pdf_data["customer_name"].lower():
        classification_type = "Others"

    if organization_code == "VFM" and "bol" in classification_type.lower():
        classification_type = "Delivery Order"
    
    if organization_code == "SFS" and pdf_text["orders_per_page"] == "single":
        if pdf_data["word"] == "MCI":
            classification_type = "Delivery Order"
        else:
            classification_type = "Others"

    if organization_code == "GT" and "delivery" in classification_type.lower():
        classification_type = "Others"

    # New Rule for NEX
    if organization_code.upper() == "NEX":
        from_country = (pdf_data['stops'][0].get("country") or "").lower()
        to_country = (pdf_data['stops'][1].get("country") or "").lower()
        # from_country = (pdf_data["from_address"][0].get("Country") or "").lower()
        # to_country = (pdf_data["to_address"][0].get("Country") or "").lower()
        country_list = ["us", "united states", "usa"]
        if from_country.lower() in country_list and to_country not in country_list:
            classification_type = "Pickup Order"

    # Legacy 3PL - Should classify the document based on the state value in the from and to address
    if "L3PL" == organization_code:
        from_state = (pdf_data['stops'][0].get("state") or "").lower()
        to_state = (pdf_data['stops'][1].get("state") or "").lower()
        # from_state = (pdf_data["from_address"][0].get("State") or "").lower()
        # to_state = (pdf_data["to_address"][0].get("State") or "").lower()

        if from_state in ["al", "tn"] and to_state in ["al", "tn"]:
            classification_type = "Others"
        elif from_state == "al":
            classification_type = "Pickup Order"
        elif to_state == "al":
            classification_type = "Delivery Order"
        else:
            classification_type = "Others"

    # Myers Freight with account name "TPA51" should classify the document
    if account_code == "TPA51" and organization_code == "MFSV":
        to_address = pdf_data['stops'][1]
        from_address = pdf_data['stops'][0]
        if to_address and from_address:
            classification_type = "Delivery Order"
        elif to_address:
            classification_type = "Delivery Order"
        elif from_address:
            classification_type = "Pickup Order"

    # # if both shipper and consignee addresses are same in state then classification_type should be Delivery and pickup
    # if organization_code == "MKS":
    #     if pdf_data["to_address"][0]["State"] and pdf_data["from_address"][0]["State"]:
    #         if pdf_data["to_address"][0]["State"].lower() == pdf_data["from_address"][0]["State"].lower():
    #             classification_type = "Others"
    #     if pdf_data["from_address"][0]["State"]:
    #         if pdf_data["from_address"][0]["State"].lower() != "nv" and classification_type.lower() in ["bol","others", "delivery order"]:
    #             classification_type = "Others"
    #     if pdf_data["origin_port"] and pdf_data["from_address"][0]["City"]:
    #         if not pdf_data["MWB_numbers"] and not pdf_data["carrier_name"] and classification_type.lower() in ["bol","others"] and (pdf_data["origin_port"] not in ["phx","las", "PHX", "LAS"] or pdf_data["from_address"][0]["City"].lower() not in ["phoenix","las vegas"]):
    #             classification_type = "Others"

    if organization_code == "MKS":
        if pdf_data['stops'][1]['state'] and pdf_data['stops'][0]['state']:
            if pdf_data['stops'][1]['state'].lower() == pdf_data['stops'][0]['state'].lower():
                classification_type = "Others"

        if pdf_data['stops'][0]['state']:
            if pdf_data['stops'][0]['state'].lower() != "nv" and classification_type.lower() in ["bol","others", "delivery order"]:
                classification_type = "Others"

        if pdf_data['origin_port'] and pdf_data['stops'][0]['city']:
            for i in pdf_data['references']:
                if i['qualifier'].lower().strip() or i['qual_desc'].lower().strip() in ["mawb", "mwb", "master airway bill"]:
                    MWB_numbers = i['identifier']
                if not MWB_numbers and not pdf_data['carrier_name'] and classification_type.lower() in ["bol", "others"] and (pdf_data["origin_port"] not in ["phx","las", "PHX", "LAS"] or pdf_data['stops'][0]['city'].lower() not in ["phoenix","las vegas"]):
                    classification_type = "Others"
                    break


    return classification_type