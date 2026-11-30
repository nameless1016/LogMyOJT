from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import PlacementForm
from .models import OJTPlacement
from .selectors import placements_for_user
from .services import get_active_placement, save_placement


def _notify_placement_saved(request, placement, out_of_range_count):
    messages.success(request, f"OJT Placement at '{placement.company_name}' saved successfully!")
    if out_of_range_count:
        messages.warning(
            request,
            f"{out_of_range_count} existing time log(s) fall outside the updated date range "
            f"({placement.start_date} to {placement.end_date}). No logs were deleted.",
        )


@login_required(login_url='login:login')
def placement_view(request):
    """View or update the active placement, and list earlier placements."""
    profile = getattr(request.user, 'profile', None)
    all_placements = list(placements_for_user(request.user))
    active_placement = all_placements[0] if all_placements else None
    earlier_placements = all_placements[1:]

    if request.method == 'POST':
        form = PlacementForm(request.POST, instance=active_placement)
        if form.is_valid():
            placement, out_of_range_count = save_placement(request.user, form)
            _notify_placement_saved(request, placement, out_of_range_count)
            return redirect('placement:placement')
    else:
        form = PlacementForm(instance=active_placement)

    return render(request, 'placement/placement.html', {
        'profile': profile,
        'form': form,
        'active_placement': active_placement,
        'earlier_placements': earlier_placements,
        'editing_placement': active_placement,
        'active_tab': 'placement',
    })


@login_required(login_url='login:login')
@require_POST
def placement_save_view(request):
    """POST endpoint used by the dashboard first-time setup form."""
    active_placement = get_active_placement(request.user)
    form = PlacementForm(request.POST, instance=active_placement)
    if form.is_valid():
        placement, out_of_range_count = save_placement(request.user, form)
        _notify_placement_saved(request, placement, out_of_range_count)
        return redirect('home:home')

    for field, errs in form.errors.items():
        for err in errs:
            messages.error(request, err)
    return redirect('home:home')


@login_required(login_url='login:login')
def placement_edit_view(request, pk):
    """Edit a specific placement owned by the logged-in user (404 otherwise)."""
    profile = getattr(request.user, 'profile', None)
    target_placement = get_object_or_404(OJTPlacement, pk=pk, user=request.user)
    all_placements = list(placements_for_user(request.user))
    active_placement = all_placements[0] if all_placements else None
    earlier_placements = [p for p in all_placements if p.pk != target_placement.pk]

    if request.method == 'POST':
        form = PlacementForm(request.POST, instance=target_placement)
        if form.is_valid():
            placement, out_of_range_count = save_placement(request.user, form)
            _notify_placement_saved(request, placement, out_of_range_count)
            return redirect('placement:placement')
    else:
        form = PlacementForm(instance=target_placement)

    return render(request, 'placement/placement.html', {
        'profile': profile,
        'form': form,
        'active_placement': active_placement,
        'earlier_placements': earlier_placements,
        'editing_placement': target_placement,
        'active_tab': 'placement',
    })
