# Mock API records live in one shared JSON table

Each Mock API has its own user-defined columns, so the obvious design is a real Postgres table per Mock API. We instead keep definitions in one table and all records, as JSON, in a second one. User-typed column titles then never become SQL identifiers, creating a Mock API needs no schema change, and deleting one is an ordinary row delete. The cost is slower filtering and no database-level type checks, so the service validates types itself and caps how many records a Mock API can hold.
