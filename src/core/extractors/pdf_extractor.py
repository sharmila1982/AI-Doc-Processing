# Importing all necessary libraries
import concurrent.futures
import re
import time
import concurrent.futures
import uuid
import json
import os
import shutil
import base64
import schedule
import threading


from fastapi import HTTPException
from openai import max_retries



from src.core.processing.classification import classify_doc
from src.core.processing.postprocess import postprocess
from src.core.processing.splitter import split_pdf_by_orders
from src.services.llm import run_document_formatter as formatter
from src.core.processing.prompts import stg_prompt, multi_ltl_prompt, multi_prompt, visual_comfort, ltl_prompt, \
    vfm_prompt, cll, total_truck_prompt, prompt, SE, MAF, ssf, gt_prompt
from src.services.vertex_ai_service import processor
from src.core.processing.genericlogic import generic_logics


PROCESSED_DIR = os.path.join(os.getcwd(), "Processed_pdfs")


def pdf_extractor(filename, pdf_path, account_name, organization_code, warehouse_code=None, account_code=None):


    try:

        # Get OCR processed pages
        text_in_all_pages: list = formatter(pdf_path, organization_code)
        print(f"|DEBUG  | Order segregation and Classification Done")
        print(text_in_all_pages)

        pages_list = [order['pages'] for order in text_in_all_pages]
        print(pages_list)

        # Split PDF by orders
        # When splitting, keep files in temp_orders
        output_files = split_pdf_by_orders(pdf_path, pages_list, output_dir="temp_orders")
        for order, path in zip(text_in_all_pages, output_files):
            order['pdf_path'] = path  # Path in temp_orders


        # Prepare account names
        account_names: list = [name["Account_name"] for name in text_in_all_pages]
    except Exception as e:
        try:
            shutil.move(pdf_path, os.path.join(os.getcwd(), 'Unprocessed_pdfs'))
        except shutil.Error:
            os.remove(pdf_path)
        # print(f"|ERROR  | ERROR while extraction\nREASON: {e}")
        # raise Exception(e)

        return e

        # Function to process each order
    def process_single_order(pdf_text, organization_code, account_name ):

        failed_orders = pdf_text.copy()
        try:

            pdf_text["filename"] = "data/schemas/schema.json"
            pdf_text["organization_code"] = organization_code

            # Assign prompts based on organization
            if pdf_text["orders_per_page"] == "multi":
                if organization_code.upper() == "MFSV" and any("stg" in name.lower() for name in account_names):
                    pdf_text["prompt"] = stg_prompt
                elif organization_code.lower() == "sfs":
                    pdf_text["prompt"] = multi_ltl_prompt                
                else:
                    pdf_text["prompt"] = multi_prompt
            elif pdf_text["orders_per_page"] == "single":
                if organization_code.lower() == "vc":
                    pdf_text["prompt"] = visual_comfort
                elif organization_code.lower() == "sfs":
                    pdf_text["prompt"] = ltl_prompt
                elif organization_code.lower() == "vfm":
                    pdf_text["prompt"] = vfm_prompt
                elif organization_code.lower() == "cx" and "dsv" in pdf_text["Account_name"].lower():
                    pdf_text["prompt"] = cll
                elif organization_code.lower() in ["sk", "ttt"] :
                    pdf_text["prompt"]= total_truck_prompt
                elif organization_code.lower() in ["se", "set"]:
                    pdf_text["prompt"]= SE
                elif organization_code.lower() in ["maf", "mgm"]:
                    pdf_text["prompt"]= MAF
                elif organization_code.lower() == "ssf":
                    pdf_text["prompt"]= ssf
                elif organization_code.lower() == "gt":
                    pdf_text["prompt"]= gt_prompt
                else:
                    pdf_text["prompt"] = prompt


            # Read PDF and encode as base64

            pdf_path1 = pdf_text["pdf_path"]

            with open(pdf_path1, "rb") as file:
                encoded_string = base64.b64encode(file.read()).decode('utf-8')

            # Call the processor to extract data
            results = processor(pdf_text)

            # print(results)
            pdf_data1 = json.loads(results)
            # print(pdf_data1)
            if organization_code.lower() == "cx" and "dsv" in pdf_text["Account_name"].lower():
                routing_value = pdf_data1["routing"]
                cleaned_value = re.sub(r"\bconsignor\b|\bconsignee\b|&|:", "", routing_value, flags=re.IGNORECASE)
                cleaned_value = re.sub(r"\s+", " ", cleaned_value).strip()
                parts = cleaned_value.split()
                pdf_data1["routing"] = parts[0] if parts else ""
                # pdf_data1["references"]["identifier"] = pdf_data1["routing"]
                new_ref = {"identifier":pdf_data1["routing"],"qualifier":"routing","qual_desc":"ROUTING"}
                pdf_data1["references"].append(new_ref)

            full_data = []

            if pdf_text["orders_per_page"] != "multi":
                pdf_data1=[pdf_data1]
            for pdf_data in pdf_data1:
                # print(pdf_data)
                pdf_data = dict(pdf_data)
                pdf_data["customer_name"] = pdf_text["Account_name"]

                # Append warehouse & account IDs coming from API
                if warehouse_code:
                    pdf_data["warehouse_code"] = warehouse_code

                if account_code:
                    pdf_data["account_code"] = account_code

                if account_code:
                    pdf_data["shipper_code"] = account_code

                if organization_code:
                    pdf_data["carrier_code"] = organization_code

                classification_org_list = ["VC", "VFM", "L3PL", "MFSV", "NEX", "MKS", "SFS", "GT"]
                postprocess_org_list = ["CX", "HA", "MKS"]

                classification_type = pdf_text["Document_type"]

                if organization_code.lower() == "cx" and "dsv" in pdf_text["Account_name"].lower():
                    classification_type = "Others"

                if organization_code in classification_org_list:
                    classification_type = classify_doc(
                        organization_code=organization_code,
                        pdf_data=pdf_data,
                        account_name=account_name,
                        account_code=account_code,
                        pdf_text=pdf_text,
                        classification_type=classification_type
                    )

                # Set order_type from classification_type
                pdf_data["order_type"] = classification_type

                pdf_data = generic_logics(pdf_data, classification_type, organization_code)

                if organization_code in postprocess_org_list:
                    pdf_data = postprocess(pdf_data, pdf_text, organization_code)

                if classification_type.lower() == "delivery order":
                    pdf_data["special_handling_code"] = "D"
                    # Get items from existing stop (stop 2) to copy to the new stop
                    existing_items = []
                    if pdf_data.get("stops") and len(pdf_data["stops"]) > 0:
                        existing_items = pdf_data["stops"][0].get("items", [])

                    new_stop = {
                        "stop_num": 1,
                        "reason": "LOAD",
                        "reason_desc": "PICKUP",
                        "weight": 0,
                        "volume": 0,
                        "num_items": 0,
                        "pallets": 0,
                        "name": "Unknown Pickup",
                        "address1": None,
                        "city": None,
                        "state": None,
                        "zip": None,
                        "country": None,
                        "contact": None,
                        "levelOfService": "DEFAULT",
                        "serviceDuration": 0,
                        "is_recovery": False,
                        "is_release": False,
                        "items": existing_items
                    }

                    # Append the new stop to the first shipment's stops list
                    pdf_data["stops"].insert(0, new_stop)

                elif classification_type.lower() == "pickup order":
                    pdf_data["special_handling_code"] = "R"
                    new_stop = {
                        "stop_num": 2,
                        "reason": "UNLOAD",
                        "reason_desc": "DELIVERY",
                        "weight": 0,
                        "volume": 0,
                        "num_items": 0,
                        "pallets": 0,
                        "name": "Unknown Delivery",
                        "address1": None,
                        "city": None,
                        "state": None,
                        "zip": None,
                        "country": None,
                        "contact": None,
                        "levelOfService": "DEFAULT",
                        "serviceDuration": 0,
                        "is_recovery": False,
                        "is_release": False,
                        "items": []
                    }

                    # Append the new stop to the first shipment's stops list
                    pdf_data["stops"].append(new_stop)

                else:
                    pdf_data["special_handling_code"] = "T"

                # Add metadata
                filename_only = str("-".join(filename.split("-")[0:-1])) + ".pdf"
                pdf_data['filename'] = filename_only
                unique_id = uuid.uuid4()
                pdf_data['uniqueId'] = str(unique_id)
                split_path = pdf_text["pdf_path"]
                if split_path:
                    pdf_data["pdf_path"] = os.path.abspath(split_path)
                full_data.append(pdf_data)

            pdf_data = full_data
            # print(pdf_data)

            # Instead, just return pdf_data and keep pdf_path as is
            if pdf_text["orders_per_page"] != "multi":
             return pdf_data[0]
            return pdf_data

        except Exception as e:
            failed_orders["status"] = "Failed"
            failed_orders["reason"] = str(e)

            try:
                shutil.move(pdf_text['pdf_path'], os.path.join(os.getcwd(), 'Unprocessed_pdfs'))
            except shutil.Error:
                os.remove(pdf_text['pdf_path'])
            print(f"|ERROR  | ERROR while extraction\nREASON: {e}")
            raise Exception(e)

            return failed_orders

    # Use ThreadPoolExecutor to process all orders concurrently
    result = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(process_single_order, pdf_text, organization_code, account_name) for pdf_text in text_in_all_pages]
        try:
            for future in concurrent.futures.as_completed(futures):
                    result.append(future.result())
            # If the result is already a list of dicts
            # if isinstance(result[0], dict):
            #     result.append({"Orders_count": len(result)})

            # If the result is a list containing lists of dicts → flatten first
            # elif isinstance(result[0], list):
            #     result = [item for sublist in result for item in sublist]
            #     result.append({"Orders_count": len(result)})
        except Exception as e:
            print(f"|ERROR  | Unexpected error in thread: {e}")
            raise Exception(e)
    return result








