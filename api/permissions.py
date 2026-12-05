from rest_framework.permissions import SAFE_METHODS, BasePermission

ACTION_BY_METHOD = {'PUT': 'change', 'PATCH': 'change', 'DELETE': 'delete'}


class IsOwnerOrReadOnly(BasePermission):
    message = 'You can only change your own content.'
    owner_field = 'author'

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        owner_field = getattr(view, 'owner_field', self.owner_field)
        if getattr(obj, f'{owner_field}_id') == request.user.pk:
            return True
        action = ACTION_BY_METHOD.get(request.method)
        if action is None:
            return False
        opts = obj._meta
        return request.user.has_perm(f'{opts.app_label}.{action}_{opts.model_name}')


class HasAddPermission(BasePermission):
    message = 'Your account is not allowed to create this kind of content.'

    def has_permission(self, request, view):
        if request.method != 'POST':
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        opts = view.get_queryset().model._meta
        return request.user.has_perm(f'{opts.app_label}.add_{opts.model_name}')
