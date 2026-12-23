// Reads one page of a PDF inside its box, with the Mac's own library: its words, and a picture of it.
//
//     osascript -l JavaScript pdf.js <file> <page> <words> <picture>
//
// It answers with the number of pages, or with "locked" or "unreadable".
ObjC.import("PDFKit");
ObjC.import("AppKit");

function run([file, page, words, picture]) {
  const pdf = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(file));
  if (pdf.isNil() || !Number(pdf.pageCount)) return pdf.isNil() || !pdf.isLocked ? "unreadable" : "locked";
  if (pdf.isLocked) return "locked";
  const one = pdf.pageAtIndex(Number(page) - 1);
  if (one.isNil()) return String(pdf.pageCount);
  if (!one.string.isNil()) one.string.writeToFileAtomicallyEncodingError(words, true, $.NSUTF8StringEncoding, null);
  const drawn = one.thumbnailOfSizeForBox($.NSMakeSize(1500, 1500), $.kPDFDisplayBoxCropBox);
  const pixels = $.NSBitmapImageRep.imageRepWithData(drawn.TIFFRepresentation);
  if (!pixels.isNil()) pixels.representationUsingTypeProperties($.NSBitmapImageFileTypeJPEG, $({ NSImageCompressionFactor: 0.8 })).writeToFileAtomically(picture, true);
  return String(pdf.pageCount);
}
