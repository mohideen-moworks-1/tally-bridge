"""
TallyBridge parsers -- detect file format and parse Tally exports into
normalised :class:`ParsedData` objects.
"""

from parsers.base_parser import BaseParser, ParsedData
from parsers.detector import DetectionResult, detect_file
from parsers.csv_parser import TallyCSVParser
from parsers.xml_parser import TallyXMLParser
from parsers.excel_parser import TallyExcelParser
from parsers.text_parser import TallyTextParser

__all__ = [
    "BaseParser",
    "ParsedData",
    "DetectionResult",
    "detect_file",
    "TallyCSVParser",
    "TallyXMLParser",
    "TallyExcelParser",
    "TallyTextParser",
]
