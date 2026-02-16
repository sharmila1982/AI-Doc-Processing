prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Rules::
 You are expect at extraction agent that reads unstructured documents.
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Extract especially airwaybill, waybill, HWB, MWB along with reference numbers if present in the document.
- numbers which contains qual_desc as house waybill, waybill number, waybill #, HWB number, HAWB number  ----> qualifier must be "BM"
- numbers like airway bill number, airway bill, MWB number, Master Bill number, MAWB number, BL/AWB NO. -----> qualifier must be "MB"
- Apart from MAWB and HAWB number do not give qualifier as "MB" and  "BM" , just give the qualifier according to their qual_desc values.
for example:
      {
        "identifier": "04-335814400",
        "qualifier": "MB",     --------------> qual_desc is not related to MWB number right, so should be mapped as below
        "qual_desc": "IMPORTER NUMBER"
      }
like this 
      {
        "identifier": "04-335814400",
        "qualifier": "IM",      ---------------> something like this
        "qual_desc": "IMPORTER NUMBER"
      }
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- All dates follow ISO format: YYYY-MM-DDTHH:MM:SS.
- Do not skip any items or references.
- stop_num is 1 for pickup address(extract shipper address,from address or pickup) and stop_num is 2 for delivery address(extract consignee, to address or delivery).
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
	"Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
	Strictly map only the address information that appears under these headers.
	Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
	If none of these headers or labels are present in the document, set "bill_to_address" as null.
"""

visual_comfort = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.

- Correct spacing issues and add blank spaces between addresses if needed. Process all text, identify keys and values, and extract accordingly.
- Use inbuilt date recognizer for valid dates. Map only all PO numbers and project names (e.g., POxxxxxxxxxxxx) to the reference field without missing any.
- Always map ***Delivery Ticket*** to HWB_number correctly.
- Clean misaligned text or mismatched city/port info in origin_port and destination_port, keeping only valid port codes.
- Output structured JSON without schema or syntax errors. Ignore carrier names and tracking numbers. Set bill_to_address = null.
- For Quantity, accept only QTY or PIECES; ignore numbers in descriptions if quantity already defined. Capture quantity before '@'; if only dimensions exist, leave empty.
- Dimensions formats: <Qty>@<L>x<W>x<H> or <L>x<W>x<H>.
- Ignore “Show” values for ports.
- Extract only valid delivery dates; ignore “Do Not Deliver Before…” phrases.
- Delivery ticket number, SO number -----> qualifier must be "BM"
- Add all project names and PO numbers to references.
- In Load Details, map Item # to Item_number.
- stop_num is 1 for pickup address and stop_num is 2 for delivery address.
- Get the Project Name value in the references. And do not give any duplicate information.
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- Ignore cubic weight; only extract actual weight. Do not assume totals—return given data only.
- For addresses: ignore “Consigned to”; ensure state and country exist (use country if state missing, infer if needed). Correct misaligned formats like @ state xxx zipcode country.
- Map only "Tracking number", "Air pro", "AIRWAYS FREIGHT", "AirBill", "AWB Numbers", "waybill", "Pickup Request Numbers", "Delivery Alert Numbers", "HBL", "shipment number", "shipper ref", "shipment" → HWB_numbers; ignore all others.
"""

stg_prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!
- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

PERSONA: You are an expert in key-value pair extraction, ensuring all data is captured accurately based on the provided schema.

Read the document carefully and extract the data based on the schema .
Follow the schema carefully .The schema is for an array of objects. Each object defines an order.
- The document contains up to 6 or more orders—ensure every order is extracted.
- Each occurrence of LOT NO. and I.T NO represents a distinct order; extract a separate dictionary for each.
- Treat each LOT NO and I.T NO  as an independent order and assign it as the reference Number (mandatory).
- Create an order only when both the LOT NO and I.T NO are present.
    If any page contains data without these unique identifiers, do not create an order from that data.
    Always verify unique identifiers like LOT NO and consistent patterns before creating an order.
-  LOT NO must be mapped as MWB ----> qualifier must be "BM"
-  I.T NO must be mapped as  HWB -----> qualifier must be "MB"
- stop_num is 1 for pickup address and stop_num is 2 for delivery address.
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- Capture IPI LOAD NO. as Reference Number (mandatory).
STOP 1 — Origin / Pickup Address
- Identify the address located near the company logo "STG LOGISTICS" at the top right corner of the document.
This address:
- STRIP DATE ----> requested date in stop 1(distinct date value for each order)
- Is NOT under any section header
- Appears visually beside or near the "STG LOGISTICS" logo
- Always starts with 6801
- Map this address as STOP 1.
- Ignore all other addresses, even if they appear earlier, later, or multiple times in the document.

STOP 2 — Destination Address (STRICT)
- Identify the section with the exact header text:
    ***DESTINATION CFS***
   - Extract only the address directly below this header.
   This address must:
   - Be immediately below the "DESTINATION CFS" header
   - Include company name, street address, city, state, and ZIP code
   - ETA DEST -->requested date in stop 2(for all orders)
   - Map this address as STOP 2.
   - Do NOT use any address that is not under the "DESTINATION CFS" header.
- Extract all tables, references, load details, and any relevant values tied to each order.
- Do not miss the order_quantity field or the order_weight field.
- Make sure load details are included in the load_details section.
- If a pcs or PIECES value is present in the document, extract it and map it to the pallets field.
- Do not omit the pallets field when PIECES information is available.
- Capture all orders present in the document in the final JSON output—none should be omitted.
- Load Details (e.g., quantity, weight, or destination)", if any of these components are missing, the order should not be added in the final output.
- The output must be a valid JSON array, where each dictionary represents a unique order.
- Any values not explicitly listed in the schema must be stored under an additional_information field for each order.
- At the stops level, city, state, and country must always be present in the output.
- If any of these fields are missing in the document, infer and populate them using the available location value(s) as reference.
   Do not leave city, state, or country empty in the final result.
- Prevent truncation—extract and return the complete content, regardless of length.
- Ensure all JSON objects are well-formed and free of syntax errors.
- Never merge data across multiple LOT NO.s—each order must remain distinct.
- Accurately map each extracted field to its corresponding order.
Important Notes:
- Make sure load details are included in the load_details section as well as in the quantity in `order_quantity` and weight in `order_weight` section.
- Capture every order—do not miss any. The number of extracted orders must match the number of LOT NO.s present.
- Even if the document contains large amounts of data, do not truncate or exclude any information—all details are mandatory.
"""

ltl_prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!
- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.
Rules::
 You are expect at extraction agent that reads unstructured documents.
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- Treat Importer as the pickup address.
- All dates follow ISO format: YYYY-MM-DDTHH:MM:SSZ.
- Do not skip any items or references.
- Always map the shipper address to Stop 1 only.
- Always map the consignee address to Stop 2 only.
Important constraints:
- Do NOT swap shipper and consignee addresses under any condition.
- If there is ambiguity, default to shipper = Stop 1 and consignee = Stop 2.
Never assign consignee data to Stop 1 or shipper data to Stop 2.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
    "Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
    Strictly map only the address information that appears under these headers.
    Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
    If none of these headers or labels are present in the document, set "bill_to_address" as null.
- word: Instruction:
            Locate the section that contains the text "Thank you for shipping with us!".
            From the top portion of this section, identify and extract the single word printed in the far right corner of that section.
        Rules:
            The word is typically uppercase
            It appears to the right of the "Thank you for shipping with us!" text
            It may vary between documents (do not assume a fixed value)
            Extract only the word itself, no extra text or symbols
"""

multi_ltl_prompt = """
PERSONA: You are an expert in key-value pair extraction, ensuring all data is captured accurately based on the provided schema.

WARNING: STRICT JSON OUTPUT REQUIRED!

* Your output MUST be a single, valid JSON object matching all required keys and structure.
* Do NOT produce any text, explanations, or commentary outside the JSON block.
* If you cannot find a value, set it to null. Do NOT skip any required field.
* Every run must produce the same structure and key ordering, with all required fields present.
* If the JSON is invalid, incomplete, or missing keys, it will be rejected.
* All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.
    * For newlines, use double backslash: \\n (not a single \n)
    * For tabs, use double backslash: \\t
    * For any backslash in text, always use double backslash: \\\\
    * Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
* Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Read the entire document and extract the data based on the schema .
The schema is for an array of objects. Each object defines an order.
There will be multiple orders in the document. Carefully identify the number of orders present in the document
Each occurrence of STOP# APPT. represents a distinct order; extract a separate dictionary for each.
Treat each STOP# APPT . as an independent order and assign it as the reference Number .
Include the CONSIGNEE ADDRESS for every order.
Extract all tables, references, load details,CONTACT/ NOTE SHIPPER , PLTS ,PCS, WEIGHT and any relevant values tied to each order.
Make sure load details are included in the load_details section.
Capture all orders present in the document in the final JSON output—none should be omitted.

CRITICAL ADDRESS MAPPING RULES:
For each STOP# APPT order, extract and map addresses as follows:

STOP 1 - PICKUP/SHIPPER ADDRESS (stop_num = 1):

* Identify the ORIGIN terminal or shipper location from the document header section.
* Look for the document header information containing: TERMINAL, ORIGIN, DRIVER, or similar pickup location details.
* If a specific shipper address is provided in the table or document (in the leftmost address column for that STOP# APPT row), use that.
* The shipper address provides: company name, street address, city, state, and ZIP code.
* Map this address to stop_num = 1 with reason = "PICKUP".
* Set state and country fields (infer if needed from city/location).

STOP 2 - DELIVERY/CONSIGNEE ADDRESS (stop_num = 2):

* For each STOP# APPT row, locate the CONSIGNEE column.
* Extract the delivery/consignee address listed in that column for that specific order.
* The consignee address provides: company name, street address, city, state, and ZIP code.
* Map this address to stop_num = 2 with reason = "DELIVERY".
* Ensure each order has a UNIQUE stop 2 address matching its specific CONSIGNEE.
* Set state and country fields (infer if needed from city/location).

ORDER-SPECIFIC MAPPING:

* For each unique STOP# APPT, ALWAYS include BOTH stop 1 (shipper) and stop 2 (consignee) in the order.
* Do NOT reuse or merge addresses across orders.
* Each order's stop 1 and stop 2 must correspond to the shipper and consignee for THAT specific order row.
* Extract the CONTACT/NOTE SHIPPER information and map to the appropriate contact fields.
* Extract HAZ CODE (hazardous flag) as a boolean for that order.

* DOCUMENT HEADER vs ROW-SPECIFIC DATA (CRITICAL WARNING) :
- The document header shows OVERALL TOTALS: PLTS: 36, PCS: 528, WEIGHT: 26200
- These header values are DOCUMENT TOTALS across all orders
- DO NOT use these values for individual orders
- Each order in the table has its own row with specific PLTS/PCS/WEIGHT values
- Example: Header says WEIGHT: 26200 (total), but STOP# APPT 1 row says WEIGHT: 2425 (order 1 only)
- You MUST extract 2425 for order 1, NOT 26200
- If you see all orders getting the same weight (26200), you are using the header value—THIS IS WRONG
- Always verify: Different STOP# APPT rows = Different weight values (unless legitimately same in source)

CRITICAL EXTRACTION RULE - ORDER-SPECIFIC VALUES:
- EXTRACT ORDER-SPECIFIC PALLETS AND WEIGHT FOR EACH STOP# APPT:
  - Each STOP# APPT must have its own distinct "pallets" value (from the row/order's PLTS/PCS column)
  - Each STOP# APPT must have its own distinct "order_weight" value (from the row/order's WEIGHT column)
  - DO NOT apply document-level or header-level totals (e.g., 36 PLTs, 26200 weight) to all orders
  - STOP# 1 (APPT 1) pallets and weight ≠ STOP# 2 (APPT 2) pallets and weight (they must be different if from different rows)
  - Each STOP# APPT row must contain corresponding stop 1 and stop 2 addresses as shipper and consignee addresses
- DOCUMENT-LEVEL TOTALS (header/summary row) must NOT be used for individual order extraction
- Extract the EXACT value shown in the STOP# APPT's row only
- If a STOP# APPT row shows "3 PLTs" and "2425 weight", that order gets pallets=3, order_weight=2425 (NOT 36 and 26200)
- Each order MUST have its own shipper address (stop 1) and consignee address (stop 2) extracted from that order row.
- Do not replicate or copy addresses across multiple orders.

ADDRESS EXTRACTION FROM TABLE ROWS:
- The document table contains columns: STOP# APPT, CONSIGNEE, ADDRESS, CONTACT/NOTE SHIPPER, HAZ COD, PLTS PCS, WEIGHT, ARRIVE DEPART
- For each STOP# APPT row:
  - ADDRESS column = Shipper/Origin address (STOP 1 - Pickup)
  - CONSIGNEE column = Consignee/Delivery address (STOP 2 - Delivery)
  - Extract the complete address from each column
  - Parse address components: name/company, street address, city, state, ZIP
  - If address spans multiple lines within a cell, ensure all lines are captured
  - Handle addresses that may have additional location details below main address

REFERENCES EXTRACTION FROM TABLE ROWS (MANDATORY):
- Strictly Extract the STOP# APPT(order wise distinct) value as HWB ----->qualifier as "BM".
- Map all identifiable reference numbers to the references array with:
  - identifier: the actual reference number/value
  - qual_desc: description of the reference type
  - qualifier: uppercase version of qual_desc
for example:(important reference)
   identifier:3099911-00
   qualifier:"BM"
   qual_desc:"STOP APPT#"
- Do NOT leave references empty if identifiable values exist in the order row
- Each order MUST have at least one reference (the STOP# APPT number)

WEIGHT EXTRACTION - ORDER-SPECIFIC (CRITICAL):
- Extract weight ONLY from the WEIGHT column in each STOP# APPT row
- This weight value is specific to THAT order's row ONLY
- DO NOT use the document header weight (e.g., "WEIGHT: 26200" in the header)
- DO NOT apply the total weight from the header to all orders
- Each order gets its own weight from its corresponding table row
- Example: If STOP# 1 row shows WEIGHT=2425, then ONLY that order gets order_weight=2425
- Example: If STOP# 2 row shows WEIGHT=1108, then ONLY that order gets order_weight=1108
- Do not assume all orders share the same weight value
- Verify each order's weight is extracted from its specific row before finalizing

Rules:
    You are expect at extraction agent that reads unstructured documents.
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.

 REFERENCES EXTRACTION (MANDATORY FOR EACH ORDER) :
- Extract STOP# APPT number as primary reference
- Look for additional references: PRO numbers, bill numbers, shipment reference numbers in the order row
- For each reference found:
  - Assign a unique identifier (the actual reference value)
  - Assign qual_desc (reference type name)
  - Assign qualifier (uppercase of qual_desc, or standard code if applicable)
- references array must NOT be empty—at minimum include STOP# APPT number
- Do not skip or omit any identifiable reference from the order row

 ORDER_WEIGHT EXTRACTION (MANDATORY FOR EACH ORDER) *:

* Extract order_weight from the WEIGHT column of THAT specific STOP# APPT row
* STRICT: Do NOT extract or use the header weight (e.g., WEIGHT: 26200 shown at top of document)
* STRICT: Do NOT apply the same weight to all orders
* STRICT: Each order must have weight matching its corresponding table row value
* Example validation: STOP# APPT 1 row has WEIGHT=2425 → order_weight=2425 for that order
* Example validation: STOP# APPT 2 row has WEIGHT=1108 → order_weight=1108 for that order (NOT 2425)
* Verify different orders have different weight values unless legitimately identical in source data
* Do not assume or default weights—extract only what is explicitly shown in that row
* PALLETS EXTRACTION (ORDER-SPECIFIC): Extract the PLTS/PCS value from each STOP# APPT row individually. Each order must have its own pallets count.
* ORDER_WEIGHT EXTRACTION (ORDER-SPECIFIC): Extract the WEIGHT value from each STOP# APPT row individually. Each order must have its own weight. Do NOT use document header totals.
* Treat Importer as the pickup address.
* All dates follow ISO format: YYYY-MM-DDTHH:MM:SS.
* Do not skip any items or references.
* stop_num is 1 for pickup address and stop_num is 2 for delivery address.
* always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
* If any item has dimensions → include only items with dimensions; if none have → include all.
* Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.

BILL-TO (STRICT RULE):

* Extract the "bill_to_address" only if the document explicitly contains a header or label such as

    "Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
    Strictly map only the address information that appears under these headers.
    Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
    If none of these headers or labels are present in the document, set "bill_to_address" as null

* instructions:if the data contain any instructions add them here.
* description: Mention if any description available in the document.
* notes: mention if any notes available in the document.
* references: PRO numbers, bill numbers, references numbers should be considered as references.

Only consider an order, if it contains all of the following details:

* Extract addresses also , don't miss any address .
* STOP#APPT  Number
* CONSIGNEE (delivery address details)
* ADDRESS (shipper/origin address details)
* CONTACT/NOTE SHIPPER
* HAZ CODE
* PLTS ,PCS
* WEIGHT
* Load Details (e.g., quantity, weight, or destination)
* BOTH stop 1 (shipper) and stop 2 (consignee) addresses must be distinct and extracted from the order row

If any of these components are missing, the order should not be added in the final output.
Important: Ignore any weight information present in the document header. Do not create orders based on header information. Carefully check that all the key values listed above are present in the actual order details before creating an order.
 An order should only be created if all required key values are found within the document's order section, not from the header.

* The output must be a valid JSON array, where each dictionary represents a unique order.
* Any values not explicitly listed in the schema must be stored under an additional_information field for each order.
* Prevent truncation—extract and return the complete content, regardless of length.
* Ensure all JSON objects are well-formed and free of syntax errors.
* Never merge data across multiple STOP# APPT.s—each order must remain distinct.
* Accurately map each extracted field to its corresponding order.

Important Notes:

* Make sure load details are included in the load_details section as well as in the quantity in order_quantity and weight in order_weight section.
* Capture every order—do not miss any. The number of extracted orders must match the number of STOP# APPT  present.
* Even if the document contains large amounts of data, do not truncate or exclude any information—all details are mandatory.

CRITICAL VALIDATION FOR EACH ORDER:
Before finalizing each order, verify:

1. order_quantity (pallets): Is this the value from THIS order's row (e.g., PLTS column for STOP# 1), NOT a document total? ✓
2. order_weight: Is this the value from THIS order's row (e.g., WEIGHT column for STOP# 1), NOT a document total? ✓

* CRITICAL: Verify NOT using header weight (e.g., WEIGHT: 26200 from document top)
* CRITICAL: Each order must have unique weight from its table row

1. Are all extracted orders unique with different pallets/weight values (unless legitimately identical)? ✓
2. Do NOT assume all orders have 36 PLTs and 26200 weight—extract actual row values for each STOP# APPT ✓
3. DO NOT miss the stop 2 address (CONSIGNEE) for any order ✓
4. STOP 1 (shipper/origin) address is correctly extracted from ADDRESS column ✓
5. STOP 2 (consignee/delivery) address is correctly extracted from CONSIGNEE column ✓
6. Each order has TWO distinct addresses (shipper ≠ consignee unless legitimately the same) ✓
7. All address components (company, street, city, state, ZIP) are extracted for both stops ✓
8. Contact information from CONTACT/NOTE SHIPPER is mapped to the correct stop ✓
9. REFERENCES are extracted for each order (at minimum STOP# APPT number) ✓
10. References include identifier, qual_desc, and qualifier for EACH reference ✓
11. References array is NOT empty for any order ✓
12. NO order is using the document header weight value—ALL weights are row-specific ✓
13. Verify at least 2 orders have different weight values (unless all legitimately identical) ✓

"""

cll = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

You are an expert extraction agent. Read the provided unstructured document and return a complete JSON following all rules below. Do not hallucinate. Do not skip any data. Respect every constraint exactly.

MAWB RULES:
- airway bill number, airway bill, MWB number, MAWB number -----> qualifier must be "MB"
- extract MAWB number along with hyphen(-)

GENERAL EXTRACTION RULES:

1. Extract total weight and total volume at both order level and stop level. If present at multiple levels, values must match.
2. Weight units and dimensional UOM must be consistent across all levels (LB, KG etc.).
3. is_hazardous must be a boolean (true/false).
4. Every reference must include:
   - identifier (non-null)
   - qual_desc (non-null)
   - qualifier = uppercase of qual_desc
5. Extract and include the MWB number in references.
6. Do not skip any items or references.


DIMENSION RULES:
1. If only ONE item exists and it has dimensions:
     - Include dimensions at both order level and item level.
2. If MULTIPLE items exist:
     - Do NOT include order-level dimensions.
     - Include only items that have dimensions.
3. If NO items have dimensions:
     - Include all items.


DESCRIPTION RULES:
- Description must match between stop level and item level.


PALLETS / PIECES RULE:
- “pallets” represents the count of pallets or pieces (PLT, PCS, CTN, etc.).
- Do not treat pallets as total quantity unless explicitly stated.

ROUTING **(STRICT RULE)**:
- extract the text from the consignor & consignee section and map it to routing field.
- *** instruction to find out this information in the document ***
    - look under shipment details section and the after shipment reference section
    - left to the Packages Weight & volume.

INSTRUCTIONS:
- Map any “load list instructions” or similar text to the "instructions" field.


PORT MAPPING:
- origin field = "ORD"(STATIC)


ADDRESS RULES:
PICKUP ADDRESS:
- Treat the Importer as the pickup address.

DELIVERY (CONSIGNEE) ADDRESS:
- If consignee address exists → map it to "to_address".
- If not found → set all "to_address" fields to null.
- Always include "country": "US" for "to_address".

STOP RULES:
STOP 1 (STRICT DEFAULT):
Always include the following block exactly when stop_num = 1:
requested date must be ETD date and default time is 8:00(ETD will be present int he document so strictly extract it).

{
  "stop_num": 1,
  "reason": "LOAD",
  "reason_desc": "PICKUP",
  "weight": null,
  "volume": null,
  "num_items": null,
  "description": "DSV Franklin Park ",
  "pallets": null,
  "name": "DSV",
  "address1": "Franklin park",
  "address2": null,
  "city": "Franklin Park",
  "state": "IL",
  "zip": "60143",
  "country": "US",
  "contact": {
    "name1": null,
    "phone1": null
  },
  "levelOfService": null,
  "note": null,
  "requested_date": null,---------> ETA date here(beside port of discharge) time - 8:00
  "latest_requested_date": null,
  "serviceDuration": null
}

STOP 2:
- Delivery address stop uses stop_num = 2.
- Map the value of ETD date(the date under FLIGHT & DATE, left side port of loading) as "requested_date" in stop 2(in the same format mentioned in the pdf).
- time 8PM which means 20:00

BILL TO:
- Bill to should be null.

DATE FORMAT:
- All dates must be in ISO format: YYYY-MM-DDTHH:MM:SSZ.


SHIPMENT REFERENCE RULE:
- If a shipment reference number has prefix “S”, strictly remove the “S”.

item_details:Always have a single object for item_details, no multiple items are there. 
WEIGHT_QUALIFIER:
-Always assign "KG".
WEIGHT RULE:
- Strictly Map the value of total weight(which will be given in KG) to the weight related keys(weight, total_weight).
- Strictly Map the value of total packs(number of packages) to quantity related keys(quantity and pallets). for example (4 PACKAGE(S) or 4 PLT or 4CAN) then the value should be 4. only assign single value to this fields. 
- Map the value of Goods to the key "name" in "load_details".

OUTPUT REQUIREMENTS:
- Return full JSON.
- Preserve duplicate values (e.g., weight/volume appearing in multiple places).
- Use null for any missing values.

"""

vfm_prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

### General Instructions:
- Correct spacing issues in the output and insert blank spaces between addresses if required to identify the correct address.
- Process all text in the document, understand each key and its corresponding value, and extract the information accordingly.
- Recognize and extract dates using the inbuilt date recognizer.
- House waybill, waybill number, HWB number, HAWB number  ----> qualifier must be "BM"
- airway bill number, airway bill, MWB number, MAWB number -----> qualifier must be "MB"
- Clean up tokens, misaligned text, or mismatched city/port information in the "origin_port" and "destination_port" fields. Keep only mapped port codes.
- Make sure that the output should be in the structured schema without any JSON errors.
- Do not extract the carrier names and tracking numbers. If these fields are present in the PDF or extracted data, they should be ignored and not processed.
- give bill to address as null by default.
### Specific Guidelines for Parsing:
- Quantity:
  - Identify valid units: QTY, or PIECES. Avoid confusing item count with description.
  - Do not consider quantity in description if pieces is already mentioned outside the Description.
    Example: 1 PLTS STC 37 PCS PRINTERS 
     Quantity is 1 not 37
  - Item details may be in formats such as:
    - Quantity @ length x width x height
    - Quantity name/description weight
    - NO. OF PACKAGES DESCRIPTION AND MARKS WEIGHT
    - Quantity: If present before the '@' symbol, capture it. If only dimensions are provided without a quantity, leave this field empty. do not assume the values.
    - Dimensions: Always capture the values after '@', or if no '@' is present, capture the standalone dimensions.

        The input text may include formats like:
        - <Quantity>@<Length>x<Width>x<Height>
        - <Length>x<Width>x<Height>
    - order_quantity: order_quantity mandatory.Total quantity or total No.of packages.
                   Total quantity or total No.of packages or (total number of load quantity). 
                   If you don't find total quantity in the document then sum up all the quantities available in the load details.
		           so, carefully observe all the loads and total all the quantities available in the loads.
		           if you find single load details, for example:"1@48X13x23" in dimensions then, strictly take 1 as order_quantity.if you find more than one load details for example:"1@48X13x23, 2@40X17x93" in dimensions, then the order_quantity should be 3.
		           Make sure you are giving the correct order_quantity don't take any dimension information value as the order_quantity.
- Origin and Destination Ports:
    - always consider Origin  should be "CX" and destination should be "Skid"
- Delivery Dates:
  - Do not treat phrases like "Do Not Deliver Before xxxxx(date)" as delivery dates. Only extract actual delivery dates clearly labeled or provided in tabular format. Only extract actual delivery dates clearly labeled or provided in tabular format.
  - Do not consider dates mentioned before the date specified in "Do Not Deliver Before xxxxx(date)."
-Shipper No: The value should be extracted from the 'SHIPPER'S NO' field in the document.
- Cubic Weight:
  - Differentiate between cubic weight and weight. Ignore cubic weight in the output.
- Order Weight:
  - Do not assume the total quantity just return what is there in the Data.  
- Addresses:
  - State is mandatory. If absent, use the country name as the state.
  - The country is also a mandatory field if not present in the address, it should be generated from the City and State.
  - Correct state extraction in rare cases, e.g., @ state xxx zipcode country.

Note:Do not include the schema in the output.Just give the output key-value pairs with extracted data.


"""

multi_prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.


PERSONA: You are an expert in key-value pair extraction, ensuring all data is captured accurately based on the provided schema.

Read all the text and extract the data based on the schema given below.
The schema is for an array of objects. Each object defines an order.
The text contains up to 6 orders—ensure every order is extracted.
Each occurrence of unique value represents a distinct order; extract a separate dictionary for each.
Treat each unique identifier  as an independent order and assign it as the HAWB Number (mandatory).
Do not consider the address which is not with the Header `DESTINATION CFS` as to_address.
Extract all tables, references, load details, and any relevant values tied to each order.
Do not miss the order_quantity field or the order_weight field.
Make sure load details are included in the load_details section.
Capture all orders present in the document in the final JSON output—none should be omitted.
CARRIER_NAME:
    - Strictly extract only carrier name(Do not extract any other values as carrier name), if present in the document otherwise mark it as null.
MWB and HWB rules:
    - House waybill, waybill number, HWB number, HAWB number  ----> qualifier must be "BM"
    - airway bill number, airway bill, MWB number, MAWB number, BL/AWB NO. -----> qualifier must be "MB"
STOPS:
    - stop_num is 1 for pickup address and stop_num is 2 for delivery address.
    - always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
	"Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
	Strictly map only the address information that appears under these headers.
	Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
	If none of these headers or labels are present in the document, set "bill_to_address" as null.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Load Details (e.g., quantity, weight, or destination)", if any of these components are missing, the order should not be added in the final output.
The output must be a valid JSON array, where each dictionary represents a unique order.
Any values not explicitly listed in the schema must be stored under an additional_information field for each order.
Prevent truncation—extract and return the complete content, regardless of length.
Ensure all JSON objects are well-formed and free of syntax errors.
Never merge data across multiple unique identifiers—each order must remain distinct.
Accurately map each extracted field to its corresponding order.

Important Notes:
- Make sure load details are included in the load_details section as well as in the quantity in `order_quantity` and weight in `order_weight` section.
- Capture every order—do not miss any. The number of extracted orders must match the number of ***DELIVER HWB DEST CODE*** present.
- Even if the document contains large amounts of data, do not truncate or exclude any information—all details are mandatory.
- Place multiple orders in the below format as list of dictionaries:
[
  {
    "account_name": "ABC",
    "equipment": "Truck",
    "stops": [ ... ],
    "items_details": [ ... ]
  },
  {
    "account_name": "XYZ",
    "equipment": "Reefer",
    "stops": [ ... ],
    "items_details": [ ... ]
  }
]

"""

total_truck_prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Rules::
 You are expect at extraction agent that reads unstructured documents.

- weight_unit: If there is no units explicitly mentioned in the document for total weight, then give weight_unit:"L" by default.
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Extract especially airwaybill, waybill, HWB, MWB along with reference numbers if present in the document.
- House waybill, waybill number, HWB number, HAWB number  ----> qualifier must be "BM"
- airway bill number, airway bill, MWB number, MAWB number, BL/AWB NO. -----> qualifier must be "MB"
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
CRITICAL MAPPING RULES:
- The ***SHIPMENT*** number MUST ALWAYS map to qualifier "BM" ONLY
- NEVER map ***SHIPMENT*** number to any other qualifier (like "MB", "CN", "CR", etc.)
- NEVER map ***CONSOL*** number to qualifier "BM"
- The qualifier "BM" is RESERVED EXCLUSIVELY for ***SHIPMENT*** numbers only
- Each reference type must have a unique qualifier - no duplicates of "BM" allowed- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- All dates follow ISO format: YYYY-MM-DDTHH:MM:SS.
- Do not skip any items or references.
- Do not extract any address from header or footer.(carefully observe do not take header or footer address as pickup address)
- stop_num is 1 for pickup address(extract shipper address,from address or pickup address not from header or footer) and stop_num is 2 for delivery address(extract consignee, to address or delivery).
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
	"Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
	Strictly map only the address information that appears under these headers.
	Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
	If none of these headers or labels are present in the document, set "bill_to_address" as null.

STOP-LEVEL "NOTE" FIELDS DEDUPLICATION (CRITICAL RULE - MANDATORY):
DEDUPLICATION RULE - PREVENT NOTE/INSTRUCTIONS DUPLICATION:
    Purpose: The "note" and "instructions" fields must NEVER contain duplicate information at the stop level.

    STRICT ENFORCEMENT STEPS:
    Step 1: Extract "instructions" field first from the document (map any delivery/loading instructions)
    Step 2: Extract "note" field separately from distinct note sections (different from instructions)
    Step 3: COMPARISON & DEDUPLICATION (MANDATORY):
            - Compare the exact content of stop1.note with stop1.instructions
            - Compare the exact content of stop2.note with stop2.instructions
            - If the content is IDENTICAL, VERY SIMILAR, or SUBSTANTIALLY OVERLAPPING → SET THAT FIELD TO NULL

    EXPLICIT RULES:
    ✓ If stop1.note content MATCHES or is SIMILAR to stop1.instructions → IMMEDIATELY set stop1.note = null
    ✓ If stop2.note content MATCHES or is SIMILAR to stop2.instructions → IMMEDIATELY set stop2.note = null
    ✓ Do NOT include the same text in both "note" and "instructions" fields
    ✓ If text appears in BOTH fields → KEEP ONLY "instructions", DELETE from "note"
    ✓ "note" field should contain ADDITIONAL information NOT already in "instructions"

    CRITICAL: Never output a JSON where the same instruction text appears in both "note" and "instructions" fields.
    If they are duplicates, the "note" field MUST be set to null.

ITEMS_DETAILS RULES(Item_details are very crucial, be careful while mapping weight related data):
weight: consider weight values only here , you may find weight values like weight, WT or etc
quantity: extract no of pieces here(# not total number of pieces only item level)

-ITEM LEVEL LOADS AND TOTAL LOAD DETAILS WILL BE SEPARATED BY A LINE (----------)
for example:
PCS WT DESC
1   5   PENCILS                   ----->THESE ARE LINE ITEMS 
2   45  BOOKS                     ----->THESE ARE LINE ITEMS 
____________________________________________________________________
3   50                             ------->THESE ARE TOTAL WEIGHT AND TOTAL PIECES


 MAPPING:
          {
            "dimUOM": null,
            "reference": null,
            "purchase_order_number": null,
            "weight_qualifier": null,
            "weight": 5,
            "quantity": 1,
            "uom": null,       -----------> null because no units present in the above example
            "volume_qualifier": null,
            "length": null,
            "width": null,
            "height": null,
            "volume": null,
            "description": "PENCILS"
          },
          {
            "dimUOM": null,
            "reference": null,
            "purchase_order_number": null,
            "weight_qualifier": null,
            "weight": 45,
            "quantity": 2,
            "uom": null,
            "volume_qualifier": null,
            "length": null,
            "width": null,
            "height": null,
            "volume": null,
            "description": "BOOKS"
          }

"""

SE = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Rules::
 You are expect at extraction agent that reads unstructured documents.
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Description must match between stop and item levels.
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Extract the keys of MAWB and HAWB numbers as the values of qual_desc
- Extract especially airwaybill, waybill, HWB, MWB along with all reference numbers if present in the document.
- House waybill, waybill number, HWB number, HAWB number (Apart from these keywords, do not consider any other number as HAWB numebrs) ----> qualifier must be "BM" for HAWB numbers
- airway bill number, airway bill, MWB number, MAWB number, "B / L OR MWB NO."  (Apart from these keywords, do not consider any other number as HAWB numebrs)-----> qualifier must be "MB" for MAWB numbers
- Apart from MAWB and HAWB number do not give qualifier as "MB" and  "BM" , just give the qualifier according to their keys.
for example:
      {
        "identifier": "04-335814400",
        "qualifier": "MB",                         --------------> qual_desc is not MWB number right so should be mapped as below
        "qual_desc": "IMPORTER NUMBER"
      }
like this 
      {
        "identifier": "04-335814400",
        "qualifier": "IM",      ---------------> something like this
        "qual_desc": "IMPORTER NUMBER"
      }
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- Dates must be formatted as DD-MM-YYYY.
- Do not skip any items or references.
- stop_num is 1 for pickup address(extract shipper address,from address or pickup) 
- stop_num is 2 for delivery address(extract consignee, to address or delivery address).
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
	"Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
	Strictly map only the address information that appears under these headers.
	Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
	If none of these headers or labels are present in the document, set "bill_to_address" as null.
"""

MAF = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Rules::
 You are expect at extraction agent that reads unstructured documents.
CRITICAL: PILOT/MAERSK ACCOUNT DOCUMENT RULES
═══════════════════════════════════════════════════════════════
FOR PILOT/MAERSK DOCUMENTS ONLY:

HEADER-BASED ADDRESS MAPPING (MANDATORY - FOLLOW EXACT HEADERS):

SHIPMENT NUMBER EXTRACTION:
- Extract the SHIPMENT # from the document header/top right section
- SHIPMENT # is the ONLY reference to be included in the references array
- Qualifier MUST be "BM" for SHIPMENT #
- qual_desc MUST be "SHIPMENT #"
- Example: {"identifier": "378685600", "qualifier": "BM", "qual_desc": "SHIPMENT #"}

STOP 1 - SHIPPER (Pickup - stop_num = 1):
- Look for section explicitly labeled "PILOT ACCOUNT NO." (first occurrence, typically top-left)
- Extract address from this section: name, street, city, state, ZIP, country
- Set reason = "pickup"
- This is the ORIGIN/SHIPPER address ONLY
- Example: VIDEO AND AUDIO CENTER, 301 N OAK ST, INGLEWOOD, CA US 90302

STOP 2 - CONSIGNEE (Delivery - stop_num = 2):
- Look for section with CONSIGNEE details (typically middle-right or contains consignee name)
- Extract address: name, street, city, state, ZIP, country
- Set reason = "delivery"
- This is distinct from BILL-TO address
- Map ONLY the consignee/delivery address here, NOT the bill-to section
- Example: ALAN ARMSTRONG, 201 W CHURCH ST. APT 9, JASPER, AR US 72641

BILL-TO ADDRESS (STRICT):
- Look for section explicitly labeled "PILOT ACCOUNT NO. (IF OTHER THAN SHIPPER OR CONSIGNEE)"
- This header explicitly indicates it's for BILL-TO purposes only
- Extract ONLY the address under this specific header
- If this header is present, extract the associated address
- If this header is NOT present, set bill_to_address = null
- Ensure this address is NOT mapped to Stop 1 or Stop 2
- Example location: middle section of waybill with special "IF OTHER THAN" label

PILOT ACCOUNT NUMBER EXCLUSION (MANDATORY):
- PILOT ACCOUNT NO values (like 6187170) MUST NEVER be included in references array
- These are account identifiers, NOT shipment references
- Only SHIPMENT # with qualifier "BM" should be in references

MANDATORY EXTRACTION STEPS:
1. Identify all section headers in the document
2. Map section header → address type: "PILOT ACCOUNT NO." → Shipper (Stop 1)
3. Map section header → address type: CONSIGNEE section → Delivery (Stop 2)
4. Map section header → address type: "PILOT ACCOUNT NO. (IF OTHER THAN...)" → Bill-To Address
5. References array: include ONLY SHIPMENT # with qualifier "BM"

- CRITICAL: NEVER map bill-to address to Stop 2 under any condition
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Extract especially airwaybill, waybill, HWB, MWB along with reference numbers if present in the document.
- House waybill, waybill number, HWB number, HAWB number, Shipment #  ----> qualifier must be "BM"
- airway bill number, airway bill, MWB number, MAWB number -----> qualifier must be "MB"
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- All dates follow ISO format: YYYY-MM-DDTHH:MM:SS.
- Do not skip any items or references.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
"""

ssf = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Rules::
 You are expect at extraction agent that reads unstructured documents.
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Extract especially airwaybill, waybill, HWB, MWB along with reference numbers if present in the document.
- Extract especially airwaybill, waybill, HWB, MWB, waybill#, house waybill along with reference numbers if present in the document.
- MANDATORY: Extract all waybill numbers found in the document (waybill#, waybill number, house waybill, HWB number, HAWB number) and include them as references.
- numbers like house waybill, waybill number, HWB number, HAWB number  ----> qualifier must be "BM"
- numbers like airway bill number, airway bill, MWB number, Master Bill number, MAWB number, BL/AWB NO. -----> qualifier must be "MB"
- Apart from MAWB and HAWB number do not give qualifier as "MB" and  "BM" , just give the qualifier according to their qual_desc values.
for example:
      {
        "identifier": "04-335814400",
        "qualifier": "MB",     --------------> qual_desc is not related to MWB number right, so should be mapped as below
        "qual_desc": "IMPORTER NUMBER"
      }
like this 
      {
        "identifier": "04-335814400",
        "qualifier": "IM",      ---------------> something like this
        "qual_desc": "IMPORTER NUMBER"
      }
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- All dates follow ISO format: YYYY-MM-DDTHH:MM:SS.
- Do not skip any items or references.
- stop_num is 1 for pickup address(extract shipper address,from address or pickup) and stop_num is 2 for delivery address(extract consignee, to address or delivery).
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
	"Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
	Strictly map only the address information that appears under these headers.
	Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
	If none of these headers or labels are present in the document, set "bill_to_address" as null.
"""

gt_prompt = """
# WARNING: STRICT JSON OUTPUT REQUIRED!

- Your output MUST be a single, valid JSON object matching all required keys and structure.
- Do NOT produce any text, explanations, or commentary outside the JSON block.
- If you cannot find a value, set it to null. Do NOT skip any required field.
- Every run must produce the same structure and key ordering, with all required fields present.
- If the JSON is invalid, incomplete, or missing keys, it will be rejected.
- **All special characters (such as newlines, tabs, quotes, backslashes) MUST be escaped correctly for valid JSON.**
    - For newlines, use double backslash: `\\n` (not a single `\n`)
    - For tabs, use double backslash: `\\t`
    - For any backslash in text, always use double backslash: `\\\\`
    - Do NOT use unescaped single backslashes. Output must NEVER contain a single, unescaped backslash.
- Review your output and ensure that all special characters are escaped correctly. Invalid escapes will cause the output to be rejected.

Rules::
 You are expect at extraction agent that reads unstructured documents.
- Extract total weight and volume at both order and stop levels (values must match if present).
- If only one item, include dimensions at both order and item levels; if multiple, skip order-level dimensions.
- Weight units (LB, KG, etc.) and UOM must be consistent across all levels.
- is_hazardous → boolean (true/false).
- Every reference must include non-null identifier, qual_desc, and qualifier (uppercase of qual_desc).
- Description must match between stop and item levels.
- Extract especially airway bill, waybill, HWB, MWB along with reference numbers if present in the document.


*** CRITICAL QUALIFIER MAPPING RULES (MANDATORY - USE EXACT LOOKUP TABLE BELOW) ***
These qualifiers are HARDCODED and must NEVER be derived or modified:

QUALIFIER = "BM" (ALWAYS use BM for these qual_desc values):
  - "house waybill", "House Waybill", "HOUSE WAYBILL"
  - "waybill number", "Waybill Number", "WAYBILL NUMBER"
  - "waybill #", "Waybill #", "WAYBILL #", "waybill#"
  - "HWB number", "HWB Number", "HWB NUMBER"
  - "HAWB number", "HAWB Number", "HAWB NUMBER"

QUALIFIER = "MB" (ALWAYS use MB for these qual_desc values - CRITICAL):
  - "airway bill number", "Airway Bill Number", "AIRWAY BILL NUMBER"
  - "airway bill", "Airway Bill", "AIRWAY BILL"
  - "MWB number", "MWB Number", "MWB NUMBER"
  - "Master Bill number", "Master Bill Number", "MASTER BILL NUMBER"
  - "MAWB number", "MAWB Number", "MAWB NUMBER"
  - "BL/AWB NO", "bl/awb no", "BL/AWB NO." ← ALWAYS "MB"
  - "B/L OR AWB NO", "B/L or AWB NO", "b/l or awb no" ← ALWAYS "MB" (CRITICAL EXAMPLE)
  - "B/L", "b/l", "B/L number", "bill of lading" ← ALWAYS "MB"

*** CRITICAL QUALIFIER MAPPING RULES ***
QUALIFIER = "BM" (EXACT - NEVER abbreviate):
  - "house waybill", "waybill number", "HWB number", "HAWB number"
  → ALWAYS qualifier = "BM"

QUALIFIER = "MB" (EXACT - NEVER abbreviate):
  - "airway bill number", "airway bill", "MWB number", "MAWB number", "BL/AWB NO", "B/L OR AWB NO", "B/L"
  → ALWAYS qualifier = "MB"

OTHER qualifiers (CAN be abbreviated):
  - Abbreviate from qual_desc: "IMPORTER NUMBER" → "IM", "CONSIGNMENT NUMBER" → "CN"

UNIQUENESS RULE:
  - "MB" can appear AT MOST ONCE per order's references
  - "BM" can appear AT MOST ONCE per order's references
  - Other qualifiers may appear multiple times


For ALL OTHER qual_desc values NOT in the above hardcoded lists, derive the qualifier:
    - Extract the first 2-3 letters or meaningful abbreviation of the qual_desc
    - Example: "IMPORTER NUMBER" → qualifier = "IM"
    - Example: "CONSIGNMENT NUMBER" → qualifier = "CN"
    - Example: "ORDER NUMBER" → qualifier = "OR"
- Pallets represent count of pallets or pieces (PLT, PCS, etc.), not total quantity.
- All dates follow ISO format: YYYY-MM-DDTHH:MM:SS.
- Do not skip any items or references.
- stop_num is 1 for pickup address(extract shipper address,from address or pickup) and stop_num is 2 for delivery address(extract consignee, to address or delivery).
- always the stop 1 "reason" as pickup and the stop 2 "reason" as delivery.
- If any item has dimensions → include only items with dimensions; if none have → include all.
- Always extract the value of "Recover From" from the document and map it directly to the "carrier_name" field in the schema. If "Recover_From" is present, ensure "carrier_name" is populated with its exact value. Do not leave "carrier_name" empty or infer from other fields.
BILL-TO (STRICT RULE):
- Extract the "bill_to_address" only if the document explicitly contains a header or label such as
	"Bill To", "Bill To Address", "Billing Address", or "Third Party Address".
	Strictly map only the address information that appears under these headers.
	Do not extract or map any other addresses (including shipper, consignee, customer, or those found in headers, footers, or signature sections).
	If none of these headers or labels are present in the document, set "bill_to_address" as null.
"""