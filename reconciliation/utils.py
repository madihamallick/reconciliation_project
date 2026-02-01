import pandas as pd
import re

def extract_tran_id(text):
    if pd.isna(text):
        return None
    match = re.findall(r'(\d+)', str(text))
    return match[-1] if match else None


def extract_partner_pin(description):
    # after 'Pvt TtP,' take the next word
    if pd.isna(description):
        return None
    match = re.search(r'Pvt TtP,\s*(\S+)', str(description))
    # take the last 9 characters of the matched word
    if match:
        return match.group(1)[-9:]
    return None

def clean_amount(series):
    return pd.to_numeric(
        series.astype(str)
        .str.replace(",", "", regex=False)
        .str.replace("(", "-", regex=False)
        .str.replace(")", "", regex=False),
        errors="coerce"
    )


def process_files(statement_file, settlement_file):
    # ===============================
    # STATEMENT FILE
    # ===============================

    # Skip first 9 rows + row 11 as per requirement and read till 81st row
    statement = pd.read_excel(statement_file, skiprows=list(range(9)) + [10], nrows=69)
    statement = statement.dropna(how="all").reset_index(drop=True)

    type_col = statement.columns[1]
    description_col = statement.columns[3]
    amount_col = statement.columns[11]

    # Extract PartnerPin
    statement["PartnerPin"] = statement[description_col].apply(extract_partner_pin)

    # Duplicate logic
    statement["IsDuplicate"] = statement["PartnerPin"].duplicated(keep=False)


    def tag_statement(row):
        print(row[type_col], row["IsDuplicate"])

        if row[type_col] == "Dollar received":
            return "Should Not Reconcile"
        elif row[type_col] == "Cancel" and row["IsDuplicate"]:
            return "Should Reconcile"
        else:
            return "Should Reconcile"

    statement["Tag"] = statement.apply(tag_statement, axis=1)


    # ===============================
    # SETTLEMENT FILE
    # ===============================

    # Skip first 2 rows
    settlement = pd.read_excel(settlement_file, skiprows=[0, 1])
    settlement = settlement.dropna(how="all").reset_index(drop=True)

    partner_col = settlement.columns[3]  # Col D
    type_col_settle = settlement.columns[5]  # Col F
    payout_col = settlement.columns[10]  # Col K
    rate_col = settlement.columns[12]  # Col M

    settlement["estimate_amount_usd"] = clean_amount(settlement[payout_col]) / pd.to_numeric(settlement[rate_col], errors="coerce")
    
    settlement["PartnerPin"] = settlement[partner_col].astype(str).str.strip()
    # take last 9 characters of PartnerPin
    settlement["PartnerPin"] = settlement["PartnerPin"].str[-9:]

    settlement["IsDuplicate"] = settlement["PartnerPin"].duplicated(keep=False)

    def tag_settlement(row):
        return "Should Reconcile"  # All rows are reconciled, Cancel + duplicate handled implicitly

    settlement["Tag"] = settlement.apply(tag_settlement, axis=1)

    # ===============================
    # RECONCILIATION
    # ===============================
    
    # Only consider rows tagged as Should Reconcile
    stmt_reconcile = statement[statement["Tag"] == "Should Reconcile"].copy()
    settle_reconcile = settlement[settlement["Tag"] == "Should Reconcile"].copy()

    merged = pd.merge(
        settle_reconcile,
        stmt_reconcile,
        on="PartnerPin",
        how="outer",
        suffixes=("_stmt", "_settle"),
        indicator=True
    )

    # Label reconciliation status
    merged["ReconciliationStatus"] = merged["_merge"].map({
        "both": "Present in Both",
        "right_only": "Present in the Settlement File but not in the Partner Statement File",
        "left_only": "Not Present in the Settlement File but Present in the Partner Statement File"
    })

    # Calculate variance only for "Present in Both" status
    def calculate_variance(row):
        if row["ReconciliationStatus"] == "Present in Both":
            amt_stmt = clean_amount(row[amount_col + "_stmt"])
            amt_settle = row["estimate_amount_usd"]
            return amt_stmt - amt_settle
        else:
            return None
    merged["Variance"] = merged.apply(calculate_variance, axis=1)

    # show only common columns
    cols_to_show = [
        "PartnerPin",
        "ReconciliationStatus",
        "estimate_amount_usd",
        "Variance"
    ]
    merged = merged[cols_to_show]

    return merged