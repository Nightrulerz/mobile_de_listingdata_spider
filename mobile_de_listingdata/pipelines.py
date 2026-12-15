import json
from pathlib import Path


class MultiFileExportPipeline:
    def __init__(self):
        self.files = {}
        self.started = {}
        self.output_files = {}
        self.output_dir = Path("outputs")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def open_spider(self, spider):
        input_name = getattr(spider, "input_file", "default_input")
        stem = Path(input_name).stem.replace(" ", "_")

        self.output_files = {
            "ListingPageData": f"{stem}_ListingPageData.json",
            "InputData": f"{stem}_InputData.json",
            "NoData": f"{stem}_NoData.json",
        }
        for class_name, file_name in self.output_files.items():
            f = open(self.output_dir / file_name, "w", encoding="utf-8")
            f.write("[")
            self.files[class_name] = f
            self.started[class_name] = False

    def process_item(self, item, spider):
        class_name = item.__class__.__name__
        if class_name not in self.files:
            return item
        f = self.files[class_name]
        if self.started[class_name]:
            f.write(",\n")
        json.dump(dict(item), f, ensure_ascii=False)
        self.started[class_name] = True
        return item

    def close_spider(self, spider):
        for f in self.files.values():
            f.write("]")
            f.close()
