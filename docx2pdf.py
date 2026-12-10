# -*- coding: utf-8 -*-
"""把 docx 转 PDF（需本机装 Word + pywin32）。用法：python docx2pdf.py <file.docx>"""
import os, sys
import win32com.client

src = os.path.abspath(sys.argv[1])
dst = os.path.splitext(src)[0] + ".pdf"
word = win32com.client.Dispatch("Word.Application")
word.Visible = False
try:
    doc = word.Documents.Open(src)
    doc.ExportAsFixedFormat(dst, 17)  # wdExportFormatPDF
    doc.Close(False)
    print("PDF 生成：", dst)
finally:
    word.Quit()
