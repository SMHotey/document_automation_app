import os
from docx import Document as DocxDocument
from typing import Dict, Any

class DocumentGenerator:
    def generate_document(self, template_path: str, data: Dict[str, Any], output_path: str) -> str:
        if not os.path.exists(template_path):
            raise FileNotFoundError(f"Шаблон не найден: {template_path}")

        doc = DocxDocument(template_path)

        # Замена в параграфах
        for paragraph in doc.paragraphs:
            self._replace_in_paragraph(paragraph, data)

        # Замена в таблицах
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        self._replace_in_paragraph(paragraph, data)

        doc.save(output_path)
        return output_path

    def _replace_in_paragraph(self, paragraph, data: Dict[str, Any]):
        if not paragraph.text:
            return
        full_text = paragraph.text
        new_text = full_text
        for key, value in data.items():
            if value is not None:
                new_text = new_text.replace(f"{{{{{key}}}}}", str(value))
            else:
                new_text = new_text.replace(f"{{{{{key}}}}}", "")
        if new_text != full_text:
            paragraph.clear()
            paragraph.add_run(new_text)