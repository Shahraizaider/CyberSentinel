"""Private shared storage for the serverless deployment; local scans stay local."""
import json
import re
from werkzeug.exceptions import NotFound, ServiceUnavailable


class PrivateBlobStore:
    prefix = 'cybersentinel/v1/'

    def __init__(self, client=None):
        if client is None:
            from vercel.blob import sync
            client = sync
        self.client = client

    @staticmethod
    def identifier(value):
        if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', value):
            raise ValueError('Invalid storage identifier.')
        return value

    def get_json(self, path):
        try:
            return json.loads(self.client.get_blob(path, access='private').body)
        except Exception as error:
            if isinstance(error, self.client.BlobNotFoundError):
                raise NotFound('Saved item does not exist.') from None
            raise ServiceUnavailable('Saved storage is unavailable. Please try again shortly.') from None

    def put_json(self, path, value):
        try:
            self.client.put_blob(path, json.dumps(value, allow_nan=False).encode(),
                                 access='private', add_random_suffix=False,
                                 content_type='application/json', allow_overwrite=False)
        except Exception:
            raise ServiceUnavailable('The scan could not be saved. Please try again shortly.') from None

    def entries(self, prefix):
        try:
            return list(self.client.query_blobs(prefix=prefix, page_size=1000))
        except Exception:
            raise ServiceUnavailable('Saved storage is unavailable. Please try again shortly.') from None

    def save_scan(self, scan_id, result, csv_text):
        scan_id = self.identifier(scan_id)
        # Publish the history entry only after both predictions and inputs exist.
        # An interrupted index write can leave an unlisted object, never a partial scan.
        self.put_json(self.prefix + 'scans/' + scan_id + '.json', {**result, 'csv': csv_text})
        self.put_json(self.prefix + 'history/' + scan_id + '.json', result['summary'])

    def read_scan(self, scan_id):
        return self.get_json(self.prefix + 'scans/' + self.identifier(scan_id) + '.json')

    def list_scans(self):
        entries = sorted(self.entries(self.prefix + 'history/'), key=lambda item: item.uploaded_at, reverse=True)[:30]
        return [self.get_json(item.pathname) for item in entries]

    def review_prefix(self, run):
        return self.prefix + 'reviews/' + self.identifier(run) + '/'

    def reviewed(self, run):
        prefix = self.review_prefix(run)
        return sorted(item.pathname[len(prefix):-5] for item in self.entries(prefix)
                      if item.pathname.endswith('.json') and '/' not in item.pathname[len(prefix):])

    def set_review(self, run, flow, reviewed):
        path = self.review_prefix(run) + self.identifier(flow) + '.json'
        try:
            if reviewed:
                # One object per alert avoids lost updates to unrelated alerts.
                self.client.put_blob(path, b'{}', access='private', add_random_suffix=False,
                                     allow_overwrite=True, content_type='application/json')
            else:
                self.client.delete_blob(path)
        except Exception:
            raise ServiceUnavailable('The review could not be saved. Please try again shortly.') from None
