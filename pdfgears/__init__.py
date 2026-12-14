"""
PDFGEARS - A collection of tools for working with PDF files.
"""

__version__ = '0.4.0'

__all__ = [
    'describe',
    'clrbmk',
    'clrtail',
    'unboldtoc',
]

from . import describe
from . import clrbmk
from . import clrtail
from . import unboldtoc
from . import cli
