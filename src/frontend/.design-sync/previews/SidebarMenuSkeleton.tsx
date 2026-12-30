// SidebarMenuSkeleton only makes sense composed inside the full sidebar -
// this renders the same realistic Somethink sidebar composition as
// SidebarProvider.tsx (full inline duplication, not a re-export - see
// SidebarProvider.tsx for why), with the last two nav rows replaced by
// SidebarMenuSkeleton to show its real purpose: a loading placeholder row.
import {
  SidebarProvider,
  Sidebar,
  SidebarHeader,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuItem,
  SidebarMenuButton,
  SidebarMenuSkeleton,
  Avatar,
  AvatarFallback,
} from 'somethink-ui';
import { Home, FileText } from 'lucide-react';

export function Default() {
  return (
    <SidebarProvider>
      <Sidebar
        collapsible="none"
        style={{ width: 260, borderRight: '1px solid var(--sidebar-border)' }}
      >
        <SidebarHeader>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 8px' }}>
            <div
              style={{
                width: 28,
                height: 28,
                borderRadius: 8,
                background: 'var(--sidebar-primary)',
                color: 'var(--sidebar-primary-foreground)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 700,
                fontSize: 14,
              }}
            >
              S
            </div>
            <span style={{ fontWeight: 600, fontSize: 14 }}>Somethink</span>
          </div>
        </SidebarHeader>
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Điều hướng</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton isActive>
                    <Home />
                    <span>Trang chủ</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton>
                    <FileText />
                    <span>Tài liệu của tôi</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuSkeleton showIcon />
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuSkeleton showIcon />
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
        <SidebarFooter>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 8px' }}>
            <Avatar>
              <AvatarFallback>NV</AvatarFallback>
            </Avatar>
            <div style={{ display: 'flex', flexDirection: 'column' }}>
              <span style={{ fontSize: 13, fontWeight: 500 }}>Nguyễn Văn A</span>
              <span style={{ fontSize: 11, opacity: 0.7 }}>Sinh viên</span>
            </div>
          </div>
        </SidebarFooter>
      </Sidebar>
    </SidebarProvider>
  );
}
