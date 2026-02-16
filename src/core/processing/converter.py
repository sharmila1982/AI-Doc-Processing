import os
import tempfile
import uuid
from pdf2image import convert_from_path
from PIL import Image


# poppler_path = r"C:\poppler-24.07.0\Library\bin"


def pdf_to_image(filepath):
    # image = convert_from_path(filepath, poppler_path=poppler_path)
    image = convert_from_path(filepath)  # for Linux Systems (Majorly for Deployment use)
    filename = f'{str(uuid.uuid4())}.jpg'
    temp_dir = tempfile.gettempdir()
    image_path = os.path.join(temp_dir, filename)
    image[0].save(image_path, 'JPEG')

    return image_path


def image_to_pdf(image_path):
    try:
        image = Image.open(image_path)
        max_size = (2000, 2000)
        image.thumbnail(max_size, Image.Resampling.LANCZOS)
        pdf_filename = f"{str(uuid.uuid4())}.pdf"
        temp_dir = tempfile.gettempdir()
        pdf_path = os.path.join(temp_dir, pdf_filename)
        image.convert("RGB").save(pdf_path, "PDF")
        return pdf_path
    except Exception as e:
        raise Exception(f"Error converting image to PDF: {str(e)}")