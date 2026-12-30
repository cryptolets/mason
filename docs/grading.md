# Submissions and grading

## Trial isolation and network access

Use only trusted C++ code. The grader compiles and runs this code on the host. The source check catches some prohibited tokens. It cannot isolate untrusted code.

## Submit a candidate with `mason submit`

Each `mason submit` saves the editable files and the complete sweep under the submission number.

## Stage files and check parameters

Mason checks the headers for prohibited tokens before compilation.

## Run private tests in a fresh Tessera copy

TODO

## Handle batches at the deadline

TODO

## Read scores and reports

TODO

## Select and verify the trial winner

Two submissions can have the same design hash. Mason uses the submission number and hash to restore the winning design. Mason checks this design through power analysis with a second test seed.
