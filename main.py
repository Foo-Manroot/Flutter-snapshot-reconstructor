#!/usr/bin/env python3

import logging
import argparse
from pathlib import Path
from shutil import rmtree
import re

logging.basicConfig (level = logging.WARN, format = "%(levelname)8s: [%(asctime)s @ %(funcName)s:%(lineno)d] - %(message)s")
logger = logging.getLogger (__name__)


def verify_outdir_arg (out_dir: str, force: bool) -> bool:
	"""
	Verifies the validity of the out_dir argument
	"""
	# Pathlib takes care of all the path normalisations and so
	as_path = Path (out_dir)

	if as_path.exists () and not force:
		logger.critical (f"The output directory '{as_path.absolute ()}' already exists. Please, use a different name or specify `--force` to overwrite it.")
		return False

	parent = as_path.parent
	if not parent.exists () or not parent.is_dir ():
		logger.critical (f"The path to the output directory, '{as_path.absolute ()}', does not seem to exist or is not readable by this user.")
		return False

	return True


def verify_input_file (input_file: str) -> bool:
	"""
	Verifies the validity of the input_file argument
	"""
	as_path = Path (input_file)

	if not as_path.is_file ():
		logger.critical (f"The path to the kernel_blob.bin file, '{as_path.absolute ()}', does not exist or is not readable by this user.")
		return False

	return True


def create_file (filename: str, out_dir: str) -> Path:
	"""
	Normalises the filename and creates the necessary structure under the output directory
	"""
	# .resolve() takes care of normalising the path, whereas relative_to() turns it back into a path
	# relative to the output dir
	out_as_path = Path (out_dir).resolve ()
	file_as_path = out_as_path.joinpath (filename.decode ("utf-8"))\
			.resolve ()\
			.relative_to (out_as_path.parent)

	# mkdir -p
	file_as_path.parent.mkdir (exist_ok = True, parents = True)
	return file_as_path

def parse_kernel_blob (kernel_blob: str, out_dir: str, force = False, chunk_size = 4096):
	"""
	Reads the kernel_blob file in chunks defined by `chunk_size` and process them.
	"""
	out = Path (out_dir)
	try:
		out.mkdir ()
	except FileExistsError as e:
		# The `--force` option was already checked by the arg parser, but better safe than sorry...
		if force:
			logger.info (f"The output directory '{out.absolute ()}' already exists. Removing...")
			rmtree (out)
			out.mkdir ()
		else:
			logger.critical (e)
			return

	with open (kernel_blob, "rb") as f:
		# The file is typically ~100 MB. Even if there's an app out there with 10 times that size (aka: 1GB),
		# it would still fit in most RAMs comfortably
		data = f.read ()

		# The regex is used to kinda know where the filenames might be; whereas the Byte check is done to get the actual length of the data
		for match in re.finditer (b"file:///(.+?\\.dart)", data):
			logger.debug ("----------------------------------------------------------------------------------------")

			filename_start = match.start ()
			filename_end = match.end ()

			filename = match.group (1) # group(0) is the entire match

			# This should be the total length of the string.
			decoded_length = data [filename_start - 1]

			# The lengths differ -> we have to fix the conflict
			# -8 because `len ("file:///") -> 8`
			if (decoded_length - 8) != len (filename):
				logger.debug (f"Filename length mismatch! Decoded length: {decoded_length - 8} // Matched length (regex): {len (filename)} // Diff: {decoded_length - 8 - len (filename)} // Index: {hex (filename_start)}")

				# There are 2 cases:
				#	1 -> The string `.dart` probably appears somewhere in the path (like `/.dart/whatever.dart`
				#		We have to use the decoded file length to obtain the actual file name.
				#		If it ends in `.dart`, we can be mostly sure that we got the correct filename.
				#
				#	2 -> The string `file:///` actually appeared somewhere else in the source code itself or the string pool or something.
				#		We have to discard this match.
				maybe_filename = data [filename_start + 8 : filename_start + decoded_length]
				logger.debug (f"Filename (regex): {filename} // Filename (decoded length): {maybe_filename}")

				if maybe_filename.endswith (b".dart"):
					filename = maybe_filename
					filename_end = filename_start + decoded_length
					logger.debug (f"Seems like we missed a bit. Filename updated.")
				else:
					logger.debug (f"It was probably some 'file:///' string inside the source code. Continuing with the next match.")
					continue

			logger.debug (f"Filename: {filename}")

			# After some reverse engineering (aka: it may or may not work consistently), it seems that the length is encoded in the next
			# Byte(s) after the filename:
			#	if the next Byte is <= 0x7F, then the length is encoded in just that Byte, and it has to be taken at face value
			#	if it is >= 0x80, then the length is encoded in 2 Bytes, minus 0x8000
			#	if it is >= 0xC0, then the length is encoded in 4 Bytes, minus 0xC0000000
			length = data [filename_end]
			src_start = filename_end + 1
			logger.debug (f"Read one Byte for the length: {hex (length)}")

			if length >= 0xC0:
				extra_bytes = int.from_bytes (data [filename_end +1 : filename_end + 4])
				src_start += 3
				logger.debug (f"Length is >= 0xc0. Read 3 extra Bytes: {hex (extra_bytes)}")

				length = ((length << 24) + extra_bytes) - 0xC0000000
				logger.debug (f"Final calculated length: {hex (length)}")

			elif length >= 0x80:

				extra_byte = data [filename_end + 1]
				src_start += 1
				logger.debug (f"Length is >= 0x80. Read one extra Byte: {hex (extra_byte)}")

				length = ((length << 8) + extra_byte) - 0x8000
				logger.debug (f"Final calculated length: {hex (length)}")

			src = data [src_start : src_start + length]

			file = create_file (filename, out_dir)
			written = file.write_bytes (src)
			logger.info (f"{written} Bytes written to {file.name}")



def main ():
	#############
	# Arguments
	parser = argparse.ArgumentParser (description = "Parses a kernel_blob.bin file (generated in Flutter debug builds) "
								   "in a best-effort fashion to, hopefully, recover all the source code files "
								   "including their directory structure.")

	parser.add_argument ("input_file", type = str, help = "The source kernel_blob.bin extracted from the app.")

	parser.add_argument ("out_dir", type = str, help = "The output directory where to store the extracted files.")

	parser.add_argument ("-f", "--force", action = "store_true", help = "If the output directory already exists, "
				"it will be removed and a new one with the same name will be created.")

	parser.add_argument ("-v", "--verbose", action = "count", default = 0, help = "Increase the verbosity level. Can be specified up to ")

	args = parser.parse_args ()
	#############

	# Levels go from 10 (DEBUG) to 50 (CRITICAL); so we have to adjust out counted --verbose flags
	verbosity = max (50 - (args.verbose * 10), 10) # Capped to 10 (the minimal amount, indicating "DEBUG")
	logger.setLevel (verbosity)

	if verify_outdir_arg (args.out_dir, args.force) and \
		verify_input_file (args.input_file):

		parse_kernel_blob (args.input_file, args.out_dir, args.force)


if __name__ == "__main__":
	main()
