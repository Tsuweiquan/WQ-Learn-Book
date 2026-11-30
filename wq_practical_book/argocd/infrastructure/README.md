# Other ways for an appset


```yaml
spec:
  syncPolicy:
    preserveResourcesOnDeletion: true
  generators:
  - list:
      elements:
      - {env: dev,  cluster: "https://dev.example.com",  chartVersion: "21.2.3", valuesRevision: main}
      - {env: prod, cluster: "https://prod.example.com", chartVersion: "21.2.3", valuesRevision: loki-1.4.0}  # Git tag
  template:
    metadata:
      name: 'loki-{{ .env }}'
    spec:
      project: observability
      sources:
      - repoURL: registry.example.com/helm        # internal OCI Helm registry, without oci://
        chart: loki
        targetRevision: '{{ .chartVersion }}'
        helm:
          releaseName: loki
          valueFiles:
          - $values/loki/values.yaml              # shared
          - '$values/loki/values-{{ .env }}.yaml' # overrides the shared values
      - repoURL: https://git.example.com/platform/gitops-config.git
        targetRevision: '{{ .valuesRevision }}'
        ref: values
      destination:
        server: '{{ .cluster }}'
        namespace: observability
```