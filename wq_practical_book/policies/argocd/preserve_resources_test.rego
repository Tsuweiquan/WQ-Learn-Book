# Tests for preserve_resources.rego. `conftest verify` runs every rule that starts with test_.
package main

# An ApplicationSet with the given spec.syncPolicy and spec.template.spec.syncPolicy.
appset(sync_policy, app_sync_policy) := {
	"apiVersion": "argoproj.io/v1alpha1",
	"kind": "ApplicationSet",
	"metadata": {"name": "example"},
	"spec": {
		"syncPolicy": sync_policy,
		"template": {"spec": {"syncPolicy": app_sync_policy}},
	},
}

test_true_passes if {
	count(deny) == 0 with input as appset({"preserveResourcesOnDeletion": true}, {})
}

test_false_fails if {
	count(deny) == 1 with input as appset({"preserveResourcesOnDeletion": false}, {})
}

test_text_instead_of_true_fails if {
	count(deny) == 1 with input as appset({"preserveResourcesOnDeletion": "true"}, {})
}

test_missing_field_fails if {
	count(deny) == 1 with input as appset({}, {})
}

test_missing_sync_policy_fails if {
	count(deny) == 1 with input as {
		"apiVersion": "argoproj.io/v1alpha1",
		"kind": "ApplicationSet",
		"metadata": {"name": "example"},
		"spec": {},
	}
}

# Both rules fail: the right place is empty, and the wrong place is set.
test_wrong_sync_policy_fails if {
	count(deny) == 2 with input as appset({}, {"preserveResourcesOnDeletion": true})
}

test_wrong_sync_policy_fails_even_if_also_set_correctly if {
	count(deny) == 1 with input as appset(
		{"preserveResourcesOnDeletion": true},
		{"preserveResourcesOnDeletion": true},
	)
}

test_other_kinds_are_ignored if {
	count(deny) == 0 with input as {
		"apiVersion": "argoproj.io/v1alpha1",
		"kind": "Application",
		"metadata": {"name": "root"},
		"spec": {},
	}
}
