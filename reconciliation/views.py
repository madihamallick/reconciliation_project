from django.shortcuts import render
from .utils import process_files

def upload_files(request):
    context = {}

    if request.method == "POST":
        statement_file = request.FILES.get("statement")
        settlement_file = request.FILES.get("settlement")

        if statement_file and settlement_file:
            result_df = process_files(statement_file, settlement_file)
            context["table"] = result_df.to_html(index=False)

    return render(request, "upload.html", context)
