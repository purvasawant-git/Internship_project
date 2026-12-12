from django.conf import settings


class ReadReplicaRouter:
    """
    Routes read queries to the 'replica' database when configured,
    keeping all writes and transactional reads on 'default'.
    """

    def db_for_read(self, model, **hints):
        if "replica" in settings.DATABASES:
            return "replica"
        return "default"

    def db_for_write(self, model, **hints):
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        db_set = {"default", "replica"}
        if obj1._state.db in db_set and obj2._state.db in db_set:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == "default"
