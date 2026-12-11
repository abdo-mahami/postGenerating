Put one logo per tool in this folder.

File name  = tool name from tools.csv, with spaces replaced by underscores, plus .png
Size       = 1000 x 1000 pixels, PNG (transparent background is best)

Examples
  "Google Gemini"     ->  Google_Gemini.png
  "NotebookLM"        ->  NotebookLM.png
  "Otter.ai"          ->  Otter.ai.png        (only spaces change; dots and other characters stay)

Upper/lower case differences are tolerated, but keep the spelling identical to the "name" column.
Run the workflow with mode = check-sheet to see which logos are missing.
If a logo is missing, the post is still generated with a letter badge, and the Telegram message warns you.
