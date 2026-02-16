import csv
import re


# CLL MWB number prefix based address mapping from csv
def get_address_by_prefix(prefixes, filename="data/addresses/cll_address_data.csv"):
    with open(filename, mode="r", newline='', encoding='utf-8') as file:
        reader = csv.reader(file)
        next(reader)
        for row in reader:
            if row[0] == prefixes:
                return row[1]
    return None


def get_address_and_carrier(prefix,filename="data/addresses/mks_addresses.csv"):
    with open(filename, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            if row["prefix"].strip() == prefix.strip():
                address = row["Address"].strip()
                carrier = row["carrier"].strip()
                return carrier, address
    return None, None


def get_address(carrier, filename="data/addresses/mks_addresses.csv"):
    carrier_input = str(carrier).strip().lower()

    with open(filename, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)

        for row in reader:
            csv_carrier = str(row.get("carrier") or "") \
                .replace('\r', '') \
                .replace('\n', '') \
                .strip() \
                .lower()
            if carrier_input in csv_carrier or csv_carrier in carrier_input:
                return row["Address"].strip()

    return None


def postprocess(pdf_data, pdf_text, organization_code):

    # Cartage Experts - Removing Prefix 'S' from the HAWB Number

    if organization_code.lower() == "cx":
        for ref in pdf_data["references"]:
            if ref["qualifier"].strip().lower() in ["hwb","shipref", "hawb", "ship ref","shipment reference", "ship ref:", "hwb_number"] or ref["qual_desc"].strip().lower() in ["hwb", "hawb", "ship ref","shipment reference", "ship ref:", "hwb_number"]:
                hawb_number = ref["identifier"].strip()
                if str(hawb_number[0]).startswith('S') and "dsv" in pdf_text["Account_name"].lower():
                    ref["identifier"] = hawb_number[1:]
                    ref["qualifier"]="BM"
                    break

    # Horizon Air - Remove dimensions from these documents
    if "HA" == organization_code:
        for item in pdf_data["items_details"]:
            if "length" in item:
                item.pop("length")
            if "height" in item:
                item.pop("height")
            if "width" in item:
                item.pop("width")

    addresses = []
    # mapping address based on MWB number prefix, if carrier does'nt present in the document and MWB is present
    mawb_number = None
    for ref in pdf_data["references"]:
        if ref["qualifier"].lower().strip() in ["mawb", "mb"] or ref["qual_desc"] in ["mawb", "mwb"]:
            mawb_number = ref["identifier"].strip()
            break
    if organization_code == "MKS" and mawb_number:
        pdf_data["carrier_name"] = None
        try:
            var = mawb_number
        except Exception as e:
            print("NO MWB_NUMBER EXTRACTED", e)
        digits_only = re.sub(r'\D', '', var)
        prefix = digits_only[:3]
        carrier, addresses = get_address_and_carrier(prefix)
        # print(type(addresses))

        try:
            raw_address_escaped = addresses
            # Convert escaped \n sequences into actual newlines
            raw_address = raw_address_escaped.encode('utf-8').decode('unicode_escape')

            # Now split by newlines and parse
            lines = raw_address.strip().split('\n')

            pdf_data["stops"][0]["name"] = lines[0].strip()
            pdf_data["stops"][0]["address1"] = lines[1].strip()
            pdf_data["carrier_name"] = carrier
            pdf_data["stops"][0]["contact"] = {
                "name1": "",
                "phone1": ""
            }
            city_state_zip = lines[2].strip()
            city_part, state_zip_part = city_state_zip.split(',', 1)
            pdf_data["stops"][0]["city"] = city_part.strip()
            state_zip = state_zip_part.strip().split(' ')
            pdf_data["stops"][0]["state"] = state_zip[0].strip()
            pdf_data["stops"][0]["zip"] = state_zip[1].strip() if len(state_zip) > 1 else ''

        except Exception as e:
            print(f"No address found for prefix {prefix}.")

    if organization_code == "MKS" and not addresses and pdf_data["carrier_name"]:
        # print("carrier name found")
        addresses = get_address(pdf_data["carrier_name"])
        # print("successfully found address for the above carrier name")

        try:
            raw_address_escaped = addresses
            # Convert escaped \n sequences into actual newlines
            raw_address = raw_address_escaped.encode('utf-8').decode('unicode_escape')

            # Now split by newlines and parse
            lines = raw_address.strip().split('\n')

            pdf_data["stops"][0]["name"] = lines[0].strip()
            pdf_data["stops"][0]["address1"] = lines[1].strip()
            pdf_data["stops"][0]["contact"] = {
                "name1": "",
                "phone1": ""
            }
            city_state_zip = lines[2].strip()
            city_part, state_zip_part = city_state_zip.split(',', 1)
            pdf_data["stops"][0]["city"] = city_part.strip()
            state_zip = state_zip_part.strip().split(' ')
            pdf_data["stops"][0]["state"] = state_zip[0].strip()
            pdf_data["stops"][0]["country"] = state_zip[1].strip() if len(state_zip) > 2 else ''
            pdf_data["stops"][0]["zip"] = state_zip[2].strip() if len(state_zip) > 2 else ''

        except Exception as e:
            print(f"No address found for prefix {pdf_data['carrier_name'][0]}.")

    # Cartage Xperts - get the address information based on the MAWB Numbers.
    if organization_code in ["CX", "cx"] and "dsv" in pdf_text["Account_name"].lower():
        try:
            mawb_number = None
            for ref in pdf_data["references"]:
                if ref["qualifier"].lower().strip() in ["mb"] or ref["qual_desc"] in ["mawb", "mwb"]:
                    mawb_number = ref["identifier"].strip()
                    break
            var = mawb_number
        except Exception as e:
            print("NO MWB_NUMBER EXTRACTED", e)
        if var is not None:
            digits_only = re.sub(r'\D', '', var)
            prefix = digits_only[:3]
            addresses = get_address_by_prefix(prefix)
            try:
                raw_address_escaped = addresses

                # Convert escaped \n sequences into actual newlines
                raw_address = raw_address_escaped.encode('utf-8').decode('unicode_escape')

                # Now split by newlines and parse
                lines = raw_address.strip().split('\n')
                name = lines[0].strip()
                street = lines[1].strip()
                city_state_zip = lines[2].strip()
                city_part, state_zip_part = city_state_zip.split(',', 1)
                city = city_part.strip()
                state_zip = state_zip_part.strip().split(' ')
                state = state_zip[0].strip()
                zipcode = state_zip[1].strip() if len(state_zip) > 1 else ''

                pdf_data["stops"][1]["name"] = name
                pdf_data["stops"][1]["city"] = city
                pdf_data["stops"][1]["state"] = state
                pdf_data["stops"][1]["zip"] = zipcode
                pdf_data["stops"][1]["address1"] = street


            except Exception as e:
                print(f"No address found for prefix {prefix}.")


    return pdf_data