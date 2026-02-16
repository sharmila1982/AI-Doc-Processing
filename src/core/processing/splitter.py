import os
from io import BytesIO

import uuid
from PyPDF2 import PdfReader, PdfWriter
from fastapi import HTTPException


def split_pdf(pdf_path):
    try:
        if not os.path.exists(os.path.join(os.getcwd(), "temporaryPDFs")):
            os.makedirs(os.path.join(os.getcwd(), "temporaryPDFs"))

        pdf_list = []
        pdf_name_without_ext = os.path.splitext(os.path.basename(pdf_path))[0]

        with open(pdf_path, "rb") as f:
            reader = PdfReader(f)

            for page_num in range(0, len(reader.pages)):
                selected_page = reader.pages[page_num]
                writer = PdfWriter()
                writer.add_page(selected_page)
                pdf_page_name = f"{pdf_name_without_ext}_page_{page_num + 1}.pdf"
                pdf_page_path = os.path.join(os.getcwd(), "temporaryPDFs", pdf_page_name)

                with open(pdf_page_path, "wb") as file:
                    writer.write(file)

                pdf_list.append(pdf_page_path)
        return pdf_list

    except Exception as e:
        # raise HTTPException(status_code=500, detail=f"PDF Splitter Failed - {str(e)}")
        raise Exception(e)


TEMP_DIR = "temp_orders"
def split_pdf_by_orders(pdf_path: str, orders: list, output_dir="temp_orders"):
    os.makedirs(output_dir, exist_ok=True)
    reader = PdfReader(pdf_path)
    output_files = []

    for idx, pages in enumerate(orders, start=1):
        writer = PdfWriter()
        for p in pages:
            if 1 <= p <= len(reader.pages):
                writer.add_page(reader.pages[p - 1])

        file_name = f"Order_{idx}_{uuid.uuid4().hex[:6]}.pdf"
        file_path = os.path.join(output_dir, file_name)

        with open(file_path, "wb") as f:
            writer.write(f)

        output_files.append(file_path)


    return output_files