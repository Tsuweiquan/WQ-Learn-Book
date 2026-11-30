# Every ApplicationSet must set spec.syncPolicy.preserveResourcesOnDeletion to true.
#
# By default, deleting an ApplicationSet also deletes its Applications and everything they
# deployed. With this set, the deployed resources keep running. See
# https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/
#
# Conftest runs each `deny` rule against each YAML document. The document is `input`, and
# every message a rule produces is a failure.
package main

deny contains msg if {
	is_applicationset

	# `not` also covers a missing field, so this fails unless the value is exactly true.
	not input.spec.syncPolicy.preserveResourcesOnDeletion == true
	msg := sprintf(
		"ApplicationSet %s: set spec.syncPolicy.preserveResourcesOnDeletion to true, or deleting it also deletes everything its Applications deployed",
		[input.metadata.name],
	)
}

# An easy mistake: spec.template.spec.syncPolicy belongs to the generated Applications, and
# it doesn't have this field.
deny contains msg if {
	is_applicationset
	"preserveResourcesOnDeletion" in object.keys(input.spec.template.spec.syncPolicy)
	msg := sprintf(
		"ApplicationSet %s: preserveResourcesOnDeletion has no effect in spec.template.spec.syncPolicy; move it to spec.syncPolicy, next to generators",
		[input.metadata.name],
	)
}

is_applicationset if {
	startswith(input.apiVersion, "argoproj.io/")
	input.kind == "ApplicationSet"
}
