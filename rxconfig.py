import reflex as rx

config = rx.Config(
    app_name="gestion_documentos",
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
    ]
)