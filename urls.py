
"""Mapa de URLs -> vistas (el equivalente al urls.py de Django).

El nombre del endpoint es el nombre de la función de la vista.
"""
from views import admin, auth, carrito, pago, tienda, vendedor

GET = ["GET"]
POST = ["POST"]
GET_POST = ["GET", "POST"]

RUTAS = [
    # Tienda
    ("/", tienda.index, GET),
    ("/explorar", tienda.explorar, GET),
    ("/puestos", tienda.puestos, GET),
    ("/puestos/<int:puesto_id>", tienda.puesto_detalle, GET),
    ("/mapa", tienda.mapa, GET),

    # Autenticación tradicional
    ("/iniciar-sesion", auth.iniciar_sesion, GET),
    ("/acceso/<rol>", auth.acceso_rol, GET_POST),
    ("/salir", auth.salir, POST),
    ("/registro", auth.registro, GET),
    ("/registro/<rol>", auth.registro_rol, GET_POST),

    # Autenticación con Firebase
    ("/auth/firebase/<rol>", auth.autenticar_firebase, POST),
    ("/auth/vincular-google", auth.vincular_google, POST),
    ("/auth/vincular-apple", auth.vincular_apple, POST),

    # Vendedor
    ("/vendedor", vendedor.panel_vendedor, GET),
    ("/mis-productos", vendedor.mis_productos, GET),
    ("/mis-productos/nuevo", vendedor.producto_nuevo, GET_POST),
    ("/mis-productos/<int:producto_id>/editar", vendedor.producto_editar, GET_POST),
    ("/mis-productos/<int:producto_id>/estado", vendedor.producto_estado, POST),
    ("/mis-productos/<int:producto_id>/disponible", vendedor.producto_disponible, POST),
    ("/mis-productos/<int:producto_id>/eliminar", vendedor.producto_eliminar, POST),
    ("/mis-ventas", vendedor.mis_ventas, GET),

    # Carrito y pedidos
    ("/carrito", carrito.carrito, GET),
    ("/api/carrito", carrito.api_carrito, POST),
    ("/mis-pedidos", carrito.mis_pedidos, GET),

    # Pasarela de pago propia (simulada)
    ("/pago/iniciar", pago.pago_iniciar, POST),
    ("/pago/pasarela", pago.pago_pasarela, GET),
    ("/pago/pagar", pago.pago_confirmar, POST),
    ("/pago/exito", pago.pago_exito, GET),
    ("/pago/cancelar", pago.pago_cancelar, POST),

    # Administrador
    ("/admin", admin.admin_dashboard, GET),
    ("/admin/usuarios", admin.admin_usuarios, GET),
    ("/admin/usuarios/<int:usuario_id>/estado", admin.admin_usuario_estado, POST),
    ("/admin/productos", admin.admin_productos, GET),
    ("/admin/productos/<int:producto_id>/estado", admin.admin_producto_estado, POST),
    ("/admin/productos/<int:producto_id>/eliminar", admin.admin_producto_eliminar, POST),
    ("/admin/categorias", admin.admin_categorias, GET_POST),
    ("/admin/categorias/<int:categoria_id>/eliminar", admin.admin_categoria_eliminar, POST),
    ("/admin/pedidos", admin.admin_pedidos, GET),
    ("/admin/pedidos/<int:pedido_id>/estado", admin.admin_pedido_estado, POST),

    # Recuperar contraseña
    ("/recuperar-contrasena", auth.recuperar_contrasena, GET_POST),
    ("/restablecer-contrasena/<token>", auth.restablecer_contrasena, GET_POST),

    # Páginas pendientes (siempre la última: atrapa /<pagina>)
    ("/<pagina>", tienda.proximamente, GET),
]


def registrar_urls(app):
    for ruta, vista, metodos in RUTAS:
        app.add_url_rule(ruta, view_func=vista, methods=metodos)
