from django.core.management.base import BaseCommand
import json
from easlweb.api import api

class Command(BaseCommand):
    help = "Exports the Django Ninja OpenAPI schema to a JSON file."

    def handle(self, *args, **options):
        # Get the schema as a dictionary
        schema = api.get_openapi_schema()
        
        # Define the output path (relative to the project root where manage.py lives)
        output_path = "openapi.json"
        
        with open(output_path, "w") as f:
            json.dump(schema, f, indent=2)
            
        self.stdout.write(self.style.SUCCESS(f"Successfully exported OpenAPI schema to {output_path}"))
