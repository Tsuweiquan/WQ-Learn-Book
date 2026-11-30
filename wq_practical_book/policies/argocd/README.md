# Conftest - OPA

Created 1 OPA policy to ensure that all my applicationSet has `spec.syncPolicy.preserveResourcesOnDeletion` set to `true`
- wq_practical_book/policies/argocd/preserve_resources.rego

Example
```go
deny contains msg if {
	is_applicationset

	# `not` also covers a missing field, so this fails unless the value is exactly true.
	not input.spec.syncPolicy.preserveResourcesOnDeletion == true
	msg := sprintf(
		"ApplicationSet %s: set spec.syncPolicy.preserveResourcesOnDeletion to true, or deleting it also deletes everything its Applications deployed",
		[input.metadata.name],
	)
}
```
Once the policy is created, add it into the pipeine in `.github/workflows/argocd-check.yml`
