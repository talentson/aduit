import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class ExcelParser(DocumentParser):
    def supported_formats(self) -> List[str]:
        return ["xlsx", "xls"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        try:
            text = await self.extract_text(file_path)
            metadata = await self.extract_metadata(file_path)
            tables = await self._extract_all_sheets(file_path)
            return ParseResult(
                success=True, format="xlsx", text=text,
                metadata=metadata, tables=tables, pages=len(tables),
            )
        except Exception as e:
            logger.error(f"Excel parse failed: {file_path} - {e}")
            return ParseResult(success=False, format="xlsx", text="", error=str(e))

    async def extract_text(self, file_path: str) -> str:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        texts = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            sheet_text = []
            for row in ws.iter_rows(values_only=True):
                row_text = "\t".join(str(cell) if cell is not None else "" for cell in row)
                if row_text.strip():
                    sheet_text.append(row_text)
            if sheet_text:
                texts.append(f"[Sheet: {sheet_name}]\n" + "\n".join(sheet_text))
        wb.close()
        return "\n\n".join(texts)

    async def _extract_all_sheets(self, file_path: str) -> list:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        tables = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([str(cell) if cell is not None else "" for cell in row])
            if rows:
                tables.append({"sheet": sheet_name, "rows": len(rows), "data": rows})
        wb.close()
        return tables

    async def extract_metadata(self, file_path: str) -> dict:
        metadata = {"filename": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path, read_only=True)
            metadata["sheets"] = wb.sheetnames
            wb.close()
        except Exception:
            pass
        return metadata