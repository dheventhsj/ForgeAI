# Evaluation generation contract

Create cases from corpus facts, not from the generated system prompt. Preserve expected facts and source locators. Include answerable, unsupported, multi-document where possible, ambiguous, and adversarial cases. At least 20 cases are required. When selected tools support a capability grounded in source data (for example, a calculator over a catalog price), include an arithmetic case whose expected result comes from those exact source values and whose evidence points to the source row. Freeze this set before agent evaluation and reuse it unchanged through optimization.

