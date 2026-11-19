"""Small low-level DynamoDB test double with atomic transactions and paginated reads."""
import copy
from dynamo_codec import encode_item, decode_item


class DynamoError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class FakeDynamo:
    def __init__(self):
        self.tables = {"state": {}, "audit": {}}
        self.before_tx = None
        self.before_batch = None
        self.lose_response = False
        self.fail = False
        self.fail_transaction = False
        self.unprocessed_once = False
        self.unprocessed_always = False
        self.batch_sizes = []
        self.scans = 0

    def _key(self, item):
        return (item["record_id"],) if "record_id" in item else (item["event_group"], item["event_key"])

    def get_item(self, TableName, Key, ConsistentRead):
        assert ConsistentRead is True
        if self.fail:
            raise DynamoError("AccessDeniedException")
        item = self.tables[TableName].get(self._key(decode_item(Key)))
        return {"Item": copy.deepcopy(item)} if item else {}

    def put_item(self, TableName, Item, **kwargs):
        key = self._key(decode_item(Item))
        if kwargs.get("ConditionExpression") and key in self.tables[TableName]:
            raise DynamoError("ConditionalCheckFailedException")
        self.tables[TableName][key] = copy.deepcopy(Item)
        return {}

    def update_item(self, TableName, Key, **kwargs):
        key = self._key(decode_item(Key))
        item = decode_item(self.tables[TableName][key])
        values = decode_item(kwargs["ExpressionAttributeValues"])
        if item["status"] != values[":importing"] or item["migration_id"] != values[":migration"]:
            raise DynamoError("ConditionalCheckFailedException")
        item["status"] = values[":ready"]
        self.tables[TableName][key] = encode_item(item)
        return {}

    def scan(self, TableName, **kwargs):
        assert kwargs["ConsistentRead"] is True
        self.scans += 1
        rows = [item for item in self.tables[TableName].values()
                if decode_item(item).get("record_id", "").startswith("JOB#") and decode_item(item).get("is_deleted")]
        rows.sort(key=lambda item: decode_item(item)["record_id"])
        cursor = kwargs.get("ExclusiveStartKey")
        if cursor:
            key = decode_item(cursor)["record_id"]
            rows = [item for item in rows if decode_item(item)["record_id"] > key]
        page = rows[:2]
        result = {"Items": copy.deepcopy(page)}
        if len(rows) > len(page):
            result["LastEvaluatedKey"] = encode_item({"record_id": decode_item(page[-1])["record_id"]})
        return result

    def batch_get_item(self, RequestItems):
        if self.before_batch:
            callback, self.before_batch = self.before_batch, None
            callback()
        result = {}
        for table, request in RequestItems.items():
            assert request["ConsistentRead"] is True
            self.batch_sizes.append(len(request["Keys"]))
            assert len(request["Keys"]) <= 100
            if self.unprocessed_once or self.unprocessed_always:
                self.unprocessed_once = False
                return {"Responses": {}, "UnprocessedKeys": RequestItems}
            result[table] = [copy.deepcopy(self.tables[table][self._key(decode_item(key))])
                             for key in request["Keys"] if self._key(decode_item(key)) in self.tables[table]]
        return {"Responses": result, "UnprocessedKeys": {}}

    def query(self, TableName, **kwargs):
        assert kwargs["ConsistentRead"] is True
        rows = [item for item in self.tables[TableName].values() if decode_item(item)["event_group"] == "AUDIT"]
        rows.sort(key=lambda item: decode_item(item)["event_key"], reverse=not kwargs["ScanIndexForward"])
        cursor = kwargs.get("ExclusiveStartKey")
        if cursor:
            key = decode_item(cursor)["event_key"]
            rows = [item for item in rows if decode_item(item)["event_key"] < key]
        page = rows[:kwargs["Limit"]]
        result = {"Items": copy.deepcopy(page)}
        if len(rows) > len(page):
            row = decode_item(page[-1])
            result["LastEvaluatedKey"] = encode_item({"event_group": "AUDIT", "event_key": row["event_key"]})
        return result

    def transact_write_items(self, TransactItems, ClientRequestToken):
        assert len(ClientRequestToken) <= 36
        if self.before_tx:
            callback, self.before_tx = self.before_tx, None
            callback()
        if self.fail_transaction:
            raise DynamoError("AccessDeniedException")
        pending = copy.deepcopy(self.tables)
        for action in TransactItems:
            if "Update" in action:
                update = action["Update"]
                key = self._key(decode_item(update["Key"]))
                old = decode_item(pending[update["TableName"]][key])
                values = decode_item(update["ExpressionAttributeValues"])
                if old["status"] != "READY" or old["revision"] != values[":old"]:
                    raise DynamoError("TransactionCanceledException")
                old.update(revision=values[":new"], deleted_count=values[":dc"], audit_count=values[":ac"], updated_at=values[":ts"])
                pending[update["TableName"]][key] = encode_item(old)
            else:
                put = action["Put"]
                value = decode_item(put["Item"])
                key = self._key(value)
                existing = pending[put["TableName"]].get(key)
                if "attribute_not_exists" in put["ConditionExpression"]:
                    if existing:
                        raise DynamoError("TransactionCanceledException")
                else:
                    expected = decode_item(put["ExpressionAttributeValues"])[":old"]
                    if not existing or decode_item(existing)["version"] != expected:
                        raise DynamoError("TransactionCanceledException")
                pending[put["TableName"]][key] = copy.deepcopy(put["Item"])
        self.tables = pending
        if self.lose_response:
            self.lose_response = False
            raise DynamoError("InternalServerError")
        return {}
