# Flutterdump

This tool helps you recover the complete source code from a `kernel_blob.bin` file. This file is typically found in Flutter **debug** builds and basically contains the whole project packed inside a file.
You can of course run `strings` over it, but then you lose a lot of context and you can't really run things like `semgrep` over it.

After reverse-engineering the file and developing the script I actually found out that the format of the snapshot is documented here: https://github.com/dart-lang/sdk/blob/7213d50d92c9c6c5b38544dcd046a02eb1bce0e0/pkg/kernel/binary.md.
That means, I could've simply copy+pasted those structs into a Dart program and it would've (maybe?) been easier; but, alas, it's too late for that...

So, this tool basically parses the debug file and creates the whole file structure.

# Usage

There's not really much explaining required here, to be honest; all dependencies are from Python's stdlib, so you can simply run it with `-h` and check the message:

```sh
$ python main.py -h
usage: main.py [-h] [-f] [-v] input_file out_dir

Parses a kernel_blob.bin file (generated in Flutter debug builds) in a best-effort fashion to, hopefully, recover all the source code files including their directory structure.

positional arguments:
  input_file            The source kernel_blob.bin extracted from the app.
  out_dir               The output directory where to store the extracted files.

options:
  -h, --help            show this help message and exit
  -f, --force           If the output directory already exists, it will be removed and a new one with the same name will be created.
  -v, --verbose         Increase the verbosity level. Can be specified up to
```

For example:

```sh
$ time python main.py /path/to/kernel_blob.bin out_dir/

real	0m2.116s
user	0m0.396s
sys	0m1.271s
$ tree -a out_dir/
out_dir/
`-- Users
    `-- builder
        |-- .pub-cache
(...)
	|-- something.dart
	`-- whatever.dart

1324 directories, 5494 files
```

