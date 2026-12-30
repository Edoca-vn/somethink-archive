// NavigationMenuItem only makes sense composed inside a NavigationMenu.
// Radix NavigationMenu's open state for an item's content is `rootValue ===
// itemValue` (the same controlled pattern as Tabs/Menubar), so `defaultValue`
// on the root matching `value` on one NavigationMenuItem renders that item's
// dropdown open without needing a hover, in a static screenshot.
import {
  NavigationMenu,
  NavigationMenuList,
  NavigationMenuItem,
  NavigationMenuTrigger,
  NavigationMenuContent,
  NavigationMenuLink,
} from 'somethink-ui';

export function Default() {
  return (
    <NavigationMenu defaultValue="tai-lieu">
      <NavigationMenuList>
        <NavigationMenuItem>
          <NavigationMenuLink href="/">Trang chủ</NavigationMenuLink>
        </NavigationMenuItem>
        <NavigationMenuItem value="tai-lieu">
          <NavigationMenuTrigger>Tài liệu</NavigationMenuTrigger>
          <NavigationMenuContent>
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: 4,
                width: 240,
              }}
            >
              <NavigationMenuLink href="/tai-lieu/giai-tich-1">
                Giải tích 1
              </NavigationMenuLink>
              <NavigationMenuLink href="/tai-lieu/vat-ly-dai-cuong">
                Vật lý đại cương
              </NavigationMenuLink>
              <NavigationMenuLink href="/tai-lieu/co-so-du-lieu">
                Cơ sở dữ liệu
              </NavigationMenuLink>
            </div>
          </NavigationMenuContent>
        </NavigationMenuItem>
        <NavigationMenuItem>
          <NavigationMenuLink href="/gioi-thieu">Giới thiệu</NavigationMenuLink>
        </NavigationMenuItem>
      </NavigationMenuList>
    </NavigationMenu>
  );
}
